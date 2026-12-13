#!/usr/bin/env python3
"""Check a repository against the product-line rules a build can check.

Usage: check_product_line.py [--root DIR] [--account-defaults DIR] [--enforce]

The rules come from standards.md in MarcelRoozekrans/product-line:
- agents-pointer: AGENTS.md exists and points to the product-line standards.md;
- security-policy: a SECURITY.md in the repo root, .github/ or docs/, or in the account's
  .github repository, which GitHub uses as the default (pass its checkout as --account-defaults);
- package-validation: a repo with packable library projects (not development dependencies and not
  packages without a build output, such as analyzer bundles) configures package validation
  (EnablePackageValidation or PackageValidationBaselineVersion) in a project or props file, or
  calls the ZeroAlloc-Net api-compat.yml workflow, which compares with the last release the same way;
- aot: a repo with packable library projects, other than analyzers and generators, sets
  IsAotCompatible to true in a project or props file;
- no-themis-reference: no project references Themis.NET, as a package or a project (ADR-265), unless
  the repository is Themis.NET itself; test, sample and benchmark projects count too;
- contract: a docs/contract/ folder holds the generated README.md. Whether the contract is current is
  checked by the product's own CI, which can regenerate it.

Projects under tests/, test/, fixtures/, samples/ and benchmarks/, template content (a project under a
directory that holds a .template.config folder), test projects, apps (OutputType Exe) and projects with
IsPackable false are not packable libraries.

Each finding is printed as a ::warning:: annotation, or as ::error:: with --enforce. Exit code 1
means findings in enforce mode, 2 bad arguments; report mode always exits 0.
"""
import html
import os
import re
import sys

STANDARDS = "https://github.com/MarcelRoozekrans/product-line/blob/main/standards.md"
HELP = "https://github.com/MarcelRoozekrans/ci-baseline#product-line-conformance"
TOOL_DIRS = {".git", ".ci-baseline", ".account-defaults", "node_modules", "bin", "obj"}
SKIP_DIRS = TOOL_DIRS | {"tests", "test", "fixtures", "samples", "sample", "benchmarks"}
SECURITY_PLACES = ("SECURITY.md", ".github/SECURITY.md", "docs/SECURITY.md")
STANDARDS_LINK = re.compile(r"github\.com/MarcelRoozekrans/product-line/blob/[^/\s)]+/standards\.md", re.IGNORECASE)
REFERENCE_INCLUDE = re.compile(
    r"<(?:PackageReference|ProjectReference)\s[^>]*?\bInclude\s*=\s*(['\"])(.*?)\1", re.IGNORECASE | re.DOTALL)
THEMIS_NAME = re.compile(r"^Themis\.NET(?:\.[\w.-]*)?(?:\.csproj)?$", re.IGNORECASE)
THEMIS_PROJECT = re.compile(r"^Themis\.NET(\.[\w.-]+)?\.csproj$", re.IGNORECASE)
API_COMPAT_CALL = re.compile(r"^\s*(-\s*)?uses:\s*['\"]?ZeroAlloc-Net/\.github/\.github/workflows/api-compat\.ya?ml@", re.IGNORECASE | re.MULTILINE)


def _read(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as handle:
            return handle.read()
    except OSError:
        return ""


def _files(root, suffixes, skip=SKIP_DIRS):
    for directory, dirs, names in os.walk(root):
        dirs[:] = [d for d in dirs if d.lower() not in skip]
        for name in names:
            if name.endswith(suffixes):
                yield os.path.join(directory, name)


def _references_themis(text):
    """Whether a PackageReference or ProjectReference names Themis.NET. An Include holds a
    semicolon-separated list; each item counts by its package ID or project file name."""
    for match in REFERENCE_INCLUDE.finditer(text):
        # Decode entities first: the ; of &amp; or &#59; is not an item separator.
        for item in html.unescape(match.group(2)).split(";"):
            name = re.split(r"[/\\)]", item.strip())[-1]
            if THEMIS_NAME.match(name):
                return True
    return False


def _property_true(text, name):
    return re.search(r"<%s(\s[^>]*)?>\s*true\s*</%s>" % (name, name), text, re.IGNORECASE) is not None


XML_COMMENT = re.compile(r"<!--.*?-->", re.DOTALL)
IMPORT_OUTER_PROPS = re.compile(r"<Import\s[^>]*Directory\.Build\.props[^>]*>", re.IGNORECASE)
IMPORT_PROJECT = re.compile(r"""\sProject\s*=\s*(["'])(.*?)\1""", re.IGNORECASE | re.DOTALL)
THIS_FILE_DIRECTORY = re.compile(r"\$\(MSBuildThisFileDirectory\)", re.IGNORECASE)


def _read_xml(path):
    """The text of an MSBuild file without its XML comments, which MSBuild ignores."""
    return XML_COMMENT.sub("", _read(path))


def _nearest_props(root, directory):
    """The nearest Directory.Build.props at or above directory, inside root, or None."""
    directory = os.path.abspath(directory)
    top = os.path.abspath(root)
    while True:
        candidate = os.path.join(directory, "Directory.Build.props")
        if os.path.isfile(candidate):
            return candidate
        if directory == top or os.path.dirname(directory) == directory:
            return None
        directory = os.path.dirname(directory)


def _import_target(root, importer, element):
    """The file an Import element in importer points to, or None.

    A literal path, with or without $(MSBuildThisFileDirectory), resolves from the importing file's
    directory, as MSBuild does. Any other expression, such as GetPathOfFileAbove, is read as the
    usual upward search for the next Directory.Build.props above the importing file."""
    here = os.path.dirname(os.path.abspath(importer))
    top = os.path.abspath(root)
    match = IMPORT_PROJECT.search(element)
    project = match.group(2).strip() if match else ""
    literal = THIS_FILE_DIRECTORY.sub("", project).replace("\\", "/")
    if project and "$(" not in literal:
        target = os.path.normpath(os.path.join(here, literal))
        inside = target == top or target.startswith(top + os.sep)
        return target if inside and os.path.isfile(target) else None
    if here == top or os.path.dirname(here) == here:
        return None
    return _nearest_props(root, os.path.dirname(here))


def _expand_props(root, path, imported):
    """The text of path with each Directory.Build.props it imports spliced in where it stands.

    Imports are expanded in source order. imported holds every file already in the evaluation; as
    in MSBuild, an import of one of them is skipped, which also stops import cycles."""
    text = _read_xml(path)
    parts = []
    position = 0
    for match in IMPORT_OUTER_PROPS.finditer(text):
        parts.append(text[position: match.start()])
        position = match.end()
        target = _import_target(root, path, match.group(0))
        if target and os.path.abspath(target) not in imported:
            imported.add(os.path.abspath(target))
            parts.append(_expand_props(root, target, imported))
    parts.append(text[position:])
    return "".join(parts)


def _props_text(root, project_dir):
    """The text of the Directory.Build.props a project imports, with each import it makes spliced in
    where it stands.

    MSBuild imports the nearest Directory.Build.props; that file imports another one only when it
    says so, and an Import is evaluated at its position, so a property after it overrides the imported
    value and one before it is overridden. Properties are read as text without XML comments:
    conditions are not evaluated and nothing is executed."""
    nearest = _nearest_props(root, project_dir)
    if not nearest:
        return ""
    return _expand_props(root, nearest, {os.path.abspath(nearest)})


def _last(texts, pattern):
    """The value of the last match of pattern in texts, read in order, or None."""
    value = None
    for text in texts:
        for match in re.finditer(pattern, text, re.IGNORECASE):
            value = match.group(1).strip()
    return value


def _in_template(root, path):
    """Whether path lies in a dotnet new template: a directory from root down to the project's own
    folder holds a .template.config folder."""
    directory = os.path.dirname(os.path.abspath(path))
    top = os.path.abspath(root)
    while True:
        if os.path.isdir(os.path.join(directory, ".template.config")):
            return True
        if directory == top or os.path.dirname(directory) == directory:
            return False
        directory = os.path.dirname(directory)


def packable_libraries(root):
    """(path, is_component) for every packable library project."""
    found = []
    for path in _files(root, (".csproj",)):
        if _in_template(root, path):
            # Template content that dotnet new scaffolds, not a package.
            continue
        name = os.path.basename(path)[: -len(".csproj")]
        texts = [_props_text(root, os.path.dirname(path)), _read_xml(path)]
        def prop(element):
            return (_last(texts, r"<%s(?:\s[^>]*)?>([^<]*)</%s>" % (element, element)) or "").lower()
        if re.search(r"\.(Tests?|Benchmarks?|Samples?)$", name, re.IGNORECASE):
            continue
        if prop("IsTestProject") == "true" or prop("IsPackable") == "false" or prop("OutputType") in ("exe", "winexe"):
            continue
        if prop("IncludeBuildOutput") == "false" or prop("DevelopmentDependency") == "true":
            # Ships no runtime assembly: an analyzer bundle or a source package.
            continue
        component = (
            prop("IsRoslynComponent") == "true"
            or re.search(r"\.(Generators?|Analyzers?|CodeFixes|SourceGenerators?)$", name, re.IGNORECASE) is not None
        )
        found.append((path, component))
    return found


def findings(root, account_defaults=None):
    """(rule, message) for every rule the repository at root does not meet."""
    result = []
    agents = _read(os.path.join(root, "AGENTS.md"))
    if not agents:
        result.append(("agents-pointer", "AGENTS.md is missing. Add one that points to %s." % STANDARDS))
    elif not STANDARDS_LINK.search(agents):
        result.append(("agents-pointer", "AGENTS.md does not point to the product-line standards. Link %s." % STANDARDS))

    places = [os.path.join(root, p) for p in SECURITY_PLACES]
    if account_defaults and os.path.isdir(account_defaults):
        places += [os.path.join(account_defaults, p) for p in SECURITY_PLACES]
    if not any(os.path.isfile(p) for p in places):
        result.append(("security-policy", "No SECURITY.md in the repository or in the account's .github repository (ADR-248)."))

    libraries = packable_libraries(root)
    if libraries:
        settings = "\n".join(_read_xml(p) for p in _files(root, (".csproj", ".props", ".targets")))
        workflows = "\n".join(_read(p) for p in _files(os.path.join(root, ".github", "workflows"), (".yml", ".yaml")))
        baseline = re.search(r"<PackageValidationBaselineVersion(?:\s[^>]*)?>\s*[^<\s]", settings, re.IGNORECASE)
        if not (_property_true(settings, "EnablePackageValidation") or baseline or API_COMPAT_CALL.search(workflows)):
            result.append(("package-validation",
                           "%d packable library project(s), and no package validation against the last release (ADR-252). Set IsPackable to false on projects that are not published." % len(libraries)))
        runtime = [p for p, component in libraries if not component]
        if runtime and not _property_true(settings, "IsAotCompatible"):
            result.append(("aot",
                           "%d library project(s), and none sets IsAotCompatible to true (ADR-222). A product that cannot yet says so in its own ADR." % len(runtime)))

    projects = list(_files(root, (".csproj",)))
    if not any(THEMIS_PROJECT.match(os.path.basename(p)) for p in projects):
        # Every project counts here, test and sample projects too; only tool and build output folders are skipped.
        referencing = [p for p in _files(root, (".csproj", ".props", ".targets"), TOOL_DIRS) if _references_themis(_read_xml(p))]
        if referencing:
            result.append(("no-themis-reference",
                           "%s reference(s) Themis.NET. A product never references Themis.NET; Themis.NET hosts it instead (ADR-265)."
                           % ", ".join(os.path.relpath(p, root) for p in referencing)))

    contract = os.path.join(root, "docs", "contract")
    if os.path.isdir(contract) and os.listdir(contract) and not os.path.isfile(os.path.join(contract, "README.md")):
        result.append(("contract", "docs/contract/ has no generated README.md (ADR-262)."))
    return result


def main(argv):
    args = {"--root": ".", "--account-defaults": None, "--enforce": False}
    rest = list(argv)
    while rest:
        key = rest.pop(0)
        if key == "--enforce":
            args[key] = True
        elif key in ("--root", "--account-defaults") and rest:
            args[key] = rest.pop(0)
        else:
            print("::error::usage: check_product_line.py [--root DIR] [--account-defaults DIR] [--enforce]")
            return 2
    found = findings(args["--root"], args["--account-defaults"])
    level = "error" if args["--enforce"] else "warning"
    for rule, message in found:
        print("::%s title=product-line %s::%s See %s" % (level, rule, message, HELP))
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    lines = ["product-line conformance: %s" % ("conforms" if not found else "%d finding(s)%s" % (
        len(found), "" if args["--enforce"] else ", reported only"))]
    lines += ["- `%s`: %s" % (rule, message) for rule, message in found]
    if summary:
        with open(summary, "a", encoding="utf-8") as handle:
            handle.write("\n".join(lines) + "\n")
    print(lines[0])
    return 1 if found and args["--enforce"] else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
