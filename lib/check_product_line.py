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
- contract: a docs/contract/ folder holds the generated README.md. Whether the contract is current is
  checked by the product's own CI, which can regenerate it.

Projects under tests/, test/, fixtures/, samples/ and benchmarks/, test projects, apps (OutputType Exe)
and projects with IsPackable false are not packable libraries.

Each finding is printed as a ::warning:: annotation, or as ::error:: with --enforce. Exit code 1
means findings in enforce mode, 2 bad arguments; report mode always exits 0.
"""
import os
import re
import sys

STANDARDS = "https://github.com/MarcelRoozekrans/product-line/blob/main/standards.md"
HELP = "https://github.com/MarcelRoozekrans/ci-baseline#product-line-conformance"
SKIP_DIRS = {".git", ".ci-baseline", ".account-defaults", "node_modules", "bin", "obj",
             "tests", "test", "fixtures", "samples", "sample", "benchmarks"}
SECURITY_PLACES = ("SECURITY.md", ".github/SECURITY.md", "docs/SECURITY.md")
STANDARDS_LINK = re.compile(r"github\.com/MarcelRoozekrans/product-line/blob/[^/\s)]+/standards\.md", re.IGNORECASE)
API_COMPAT_CALL = re.compile(r"^\s*(-\s*)?uses:\s*['\"]?ZeroAlloc-Net/\.github/\.github/workflows/api-compat\.ya?ml@", re.IGNORECASE | re.MULTILINE)


def _read(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as handle:
            return handle.read()
    except OSError:
        return ""


def _files(root, suffixes):
    for directory, dirs, names in os.walk(root):
        dirs[:] = [d for d in dirs if d.lower() not in SKIP_DIRS]
        for name in names:
            if name.endswith(suffixes):
                yield os.path.join(directory, name)


def _property_true(text, name):
    return re.search(r"<%s(\s[^>]*)?>\s*true\s*</%s>" % (name, name), text, re.IGNORECASE) is not None


IMPORT_OUTER_PROPS = re.compile(r"<Import\s[^>]*Directory\.Build\.props[^>]*>", re.IGNORECASE)


def _props_text(root, project_dir):
    """The text of the Directory.Build.props a project imports, with each import of the next one up
    spliced in where it stands.

    MSBuild imports the nearest Directory.Build.props; that file imports the next one up only when it
    says so, and an Import is evaluated at its position, so a property after it overrides the imported
    value and one before it is overridden. Properties are read as text: conditions are not evaluated
    and nothing is executed."""
    directory = os.path.abspath(project_dir)
    top = os.path.abspath(root)
    while True:
        candidate = os.path.join(directory, "Directory.Build.props")
        if os.path.isfile(candidate):
            text = _read(candidate)
            match = IMPORT_OUTER_PROPS.search(text)
            if not match:
                return text
            at_top = directory == top or os.path.dirname(directory) == directory
            outer = "" if at_top else _props_text(root, os.path.dirname(directory))
            # Only the first import counts; a second one would import the same file again.
            return text[: match.start()] + outer + IMPORT_OUTER_PROPS.sub("", text[match.end():])
        if directory == top or os.path.dirname(directory) == directory:
            return ""
        directory = os.path.dirname(directory)


def _last(texts, pattern):
    """The value of the last match of pattern in texts, read in order, or None."""
    value = None
    for text in texts:
        for match in re.finditer(pattern, text, re.IGNORECASE):
            value = match.group(1).strip()
    return value


def packable_libraries(root):
    """(path, is_component) for every packable library project."""
    found = []
    for path in _files(root, (".csproj",)):
        name = os.path.basename(path)[: -len(".csproj")]
        texts = [_props_text(root, os.path.dirname(path)), _read(path)]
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
        settings = "\n".join(_read(p) for p in _files(root, (".csproj", ".props", ".targets")))
        workflows = "\n".join(_read(p) for p in _files(os.path.join(root, ".github", "workflows"), (".yml", ".yaml")))
        baseline = re.search(r"<PackageValidationBaselineVersion(?:\s[^>]*)?>\s*[^<\s]", settings, re.IGNORECASE)
        if not (_property_true(settings, "EnablePackageValidation") or baseline or API_COMPAT_CALL.search(workflows)):
            result.append(("package-validation",
                           "%d packable library project(s), and no package validation against the last release (ADR-252). Set IsPackable to false on projects that are not published." % len(libraries)))
        runtime = [p for p, component in libraries if not component]
        if runtime and not _property_true(settings, "IsAotCompatible"):
            result.append(("aot",
                           "%d library project(s), and none sets IsAotCompatible to true (ADR-222). A product that cannot yet says so in its own ADR." % len(runtime)))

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
