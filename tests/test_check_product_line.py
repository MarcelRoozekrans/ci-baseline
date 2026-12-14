import contextlib
import io
import os
import shutil
import sys
import tempfile
import unittest

REPO = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, os.path.normpath(os.path.join(REPO, "lib")))

import check_product_line as pl  # noqa: E402

AGENTS_OK = "# AGENTS.md\n\nFollow https://github.com/MarcelRoozekrans/product-line/blob/main/standards.md.\n"
LIBRARY = '<Project Sdk="Microsoft.NET.Sdk">\n  <PropertyGroup>\n    <TargetFramework>net10.0</TargetFramework>\n  </PropertyGroup>\n</Project>\n'
PROPS_OK = (
    "<Project>\n  <PropertyGroup>\n    <IsAotCompatible>true</IsAotCompatible>\n"
    "    <EnablePackageValidation>true</EnablePackageValidation>\n  </PropertyGroup>\n</Project>\n"
)


class RepoTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.tmp.name

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, path, text, root=None):
        full = os.path.join(root or self.root, path)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "w", encoding="utf-8") as handle:
            handle.write(text)

    def rules(self, account=None):
        return sorted(rule for rule, _ in pl.findings(self.root, account))

    def conforming(self):
        self.write("AGENTS.md", AGENTS_OK)
        self.write("SECURITY.md", "# Security\n")
        self.write("Directory.Build.props", PROPS_OK)
        self.write("src/Lib/Lib.csproj", LIBRARY)


class AgentsTest(RepoTest):
    def test_conforming_repo_has_no_findings(self):
        self.conforming()
        self.assertEqual(self.rules(), [])

    def test_missing_agents_md(self):
        self.conforming()
        os.remove(os.path.join(self.root, "AGENTS.md"))
        self.assertEqual(self.rules(), ["agents-pointer"])

    def test_agents_md_without_pointer(self):
        self.conforming()
        self.write("AGENTS.md", "# AGENTS.md\n\nBuild with dotnet build.\n")
        self.assertEqual(self.rules(), ["agents-pointer"])


    def test_agents_md_naming_another_standards_file(self):
        self.conforming()
        self.write("AGENTS.md", "# AGENTS.md\n\nSee product-line notes in docs/standards.md.\n")
        self.assertEqual(self.rules(), ["agents-pointer"])


class SecurityTest(RepoTest):
    def test_missing_policy(self):
        self.conforming()
        os.remove(os.path.join(self.root, "SECURITY.md"))
        self.assertEqual(self.rules(), ["security-policy"])

    def test_policy_in_dot_github(self):
        self.conforming()
        os.remove(os.path.join(self.root, "SECURITY.md"))
        self.write(".github/SECURITY.md", "x")
        self.assertEqual(self.rules(), [])

    def test_account_default_counts(self):
        self.conforming()
        os.remove(os.path.join(self.root, "SECURITY.md"))
        with tempfile.TemporaryDirectory() as account:
            self.write("SECURITY.md", "x", root=account)
            self.assertEqual(self.rules(account), [])


class ProjectTest(RepoTest):
    def test_library_without_validation_or_aot(self):
        self.conforming()
        self.write("Directory.Build.props", "<Project />\n")
        self.assertEqual(self.rules(), ["aot", "package-validation"])

    def test_setting_in_csproj_counts(self):
        self.conforming()
        self.write("Directory.Build.props", "<Project />\n")
        self.write("src/Lib/Lib.csproj", LIBRARY.replace("</PropertyGroup>", PROPS_OK.split("<PropertyGroup>")[1].split("</PropertyGroup>")[0] + "</PropertyGroup>"))
        self.assertEqual(self.rules(), [])

    def test_api_compat_workflow_counts_as_validation(self):
        self.conforming()
        self.write("Directory.Build.props", "<Project><PropertyGroup><IsAotCompatible>true</IsAotCompatible></PropertyGroup></Project>\n")
        self.write(".github/workflows/ci.yml", "jobs:\n  api-compat:\n    uses: ZeroAlloc-Net/.github/.github/workflows/api-compat.yml@main\n")
        self.assertEqual(self.rules(), [])

    def test_disabled_or_empty_validation_does_not_count(self):
        self.conforming()
        for props in (
            "<Project><PropertyGroup><IsAotCompatible>true</IsAotCompatible><EnablePackageValidation>false</EnablePackageValidation></PropertyGroup></Project>\n",
            "<Project><PropertyGroup><IsAotCompatible>true</IsAotCompatible><PackageValidationBaselineVersion></PackageValidationBaselineVersion></PropertyGroup></Project>\n",
        ):
            self.write("Directory.Build.props", props)
            self.assertEqual(self.rules(), ["package-validation"])

    def test_api_compat_mentioned_in_a_comment_does_not_count(self):
        self.conforming()
        self.write("Directory.Build.props", "<Project><PropertyGroup><IsAotCompatible>true</IsAotCompatible></PropertyGroup></Project>\n")
        self.write(".github/workflows/ci.yml", "# TODO: call ZeroAlloc-Net/.github/.github/workflows/api-compat.yml\njobs: {}\n")
        self.assertEqual(self.rules(), ["package-validation"])

    def test_is_packable_false_inherited_from_props(self):
        self.conforming()
        self.write("Directory.Build.props", "<Project><PropertyGroup><IsPackable>false</IsPackable></PropertyGroup></Project>\n")
        self.assertEqual(self.rules(), [])

    def test_project_overrides_inherited_is_packable(self):
        self.conforming()
        self.write("Directory.Build.props", "<Project><PropertyGroup><IsPackable>false</IsPackable></PropertyGroup></Project>\n")
        self.write("src/Lib/Lib.csproj", LIBRARY.replace("<TargetFramework>", "<IsPackable>true</IsPackable><TargetFramework>"))
        self.assertEqual(self.rules(), ["aot", "package-validation"])

    def test_nearest_props_without_import_hides_the_outer_one(self):
        self.conforming()
        self.write("Directory.Build.props", "<Project><PropertyGroup><IsPackable>false</IsPackable></PropertyGroup></Project>\n")
        self.write("src/Directory.Build.props", "<Project />\n")
        self.assertEqual(self.rules(), ["aot", "package-validation"])

    def test_nearest_props_that_imports_the_outer_one(self):
        self.conforming()
        self.write("Directory.Build.props", "<Project><PropertyGroup><IsPackable>false</IsPackable></PropertyGroup></Project>\n")
        self.write(
            "src/Directory.Build.props",
            "<Project><Import Project=\"$([MSBuild]::GetPathOfFileAbove('Directory.Build.props', '$(MSBuildThisFileDirectory)../'))\" /></Project>\n",
        )
        self.assertEqual(self.rules(), [])

    def test_property_set_before_the_import_is_overridden_by_the_import(self):
        # MSBuild evaluates an Import at its position: the outer file's true wins over the earlier false.
        self.conforming()
        self.write("Directory.Build.props", "<Project><PropertyGroup><IsPackable>true</IsPackable></PropertyGroup></Project>\n")
        self.write(
            "src/Directory.Build.props",
            "<Project><PropertyGroup><IsPackable>false</IsPackable></PropertyGroup>"
            "<Import Project=\"$([MSBuild]::GetPathOfFileAbove('Directory.Build.props', '$(MSBuildThisFileDirectory)../'))\" /></Project>\n",
        )
        self.assertEqual(self.rules(), ["aot", "package-validation"])

    def test_property_set_after_the_import_overrides_the_import(self):
        self.conforming()
        self.write("Directory.Build.props", "<Project><PropertyGroup><IsPackable>true</IsPackable></PropertyGroup></Project>\n")
        self.write(
            "src/Directory.Build.props",
            "<Project><Import Project=\"$([MSBuild]::GetPathOfFileAbove('Directory.Build.props', '$(MSBuildThisFileDirectory)../'))\" />"
            "<PropertyGroup><IsPackable>false</IsPackable></PropertyGroup></Project>\n",
        )
        self.assertEqual(self.rules(), [])

    def test_commented_import_is_not_expanded(self):
        self.conforming()
        self.write("Directory.Build.props", "<Project><PropertyGroup><IsPackable>false</IsPackable></PropertyGroup></Project>\n")
        self.write(
            "src/Directory.Build.props",
            "<Project><PropertyGroup><IsPackable>true</IsPackable></PropertyGroup>"
            "<!-- <Import Project=\"../Directory.Build.props\" /> --></Project>\n",
        )
        self.assertEqual(self.rules(), ["aot", "package-validation"])

    def test_commented_properties_do_not_count(self):
        self.conforming()
        self.write("Directory.Build.props", "<Project><PropertyGroup><!-- <IsAotCompatible>true</IsAotCompatible> -->"
                   "<EnablePackageValidation>true</EnablePackageValidation></PropertyGroup></Project>\n")
        self.write("src/Lib/Lib.csproj", LIBRARY.replace("<TargetFramework>", "<!--\n<IsPackable>false</IsPackable>\n--><TargetFramework>"))
        self.assertEqual(self.rules(), ["aot"])

    def test_literal_import_path_is_resolved_from_the_importing_file(self):
        self.conforming()
        self.write("Directory.Build.props", "<Project><PropertyGroup><IsPackable>false</IsPackable></PropertyGroup></Project>\n")
        self.write("shared/Directory.Build.props", "<Project><PropertyGroup><IsPackable>true</IsPackable></PropertyGroup></Project>\n")
        self.write(
            "src/Directory.Build.props",
            "<Project><PropertyGroup><IsPackable>true</IsPackable></PropertyGroup>"
            "<Import Project=\"../shared/Directory.Build.props\" /></Project>\n",
        )
        self.assertEqual(self.rules(), ["aot", "package-validation"])

    def test_each_distinct_import_is_expanded_in_order(self):
        self.conforming()
        self.write("Directory.Build.props", "<Project />\n")
        self.write("first/Directory.Build.props", "<Project><PropertyGroup><IsPackable>false</IsPackable></PropertyGroup></Project>\n")
        self.write("second/Directory.Build.props", "<Project><PropertyGroup><IsPackable>true</IsPackable></PropertyGroup></Project>\n")
        self.write(
            "src/Directory.Build.props",
            "<Project><Import Project=\"../first/Directory.Build.props\" />"
            "<Import Project=\"../second/Directory.Build.props\" /></Project>\n",
        )
        self.assertEqual(self.rules(), ["aot", "package-validation"])

    def test_a_file_imported_twice_is_expanded_once(self):
        # MSBuild skips an import of a file it already imported, so the later false stays last.
        self.conforming()
        self.write("Directory.Build.props", "<Project><PropertyGroup><IsPackable>true</IsPackable></PropertyGroup></Project>\n")
        self.write(
            "src/Directory.Build.props",
            "<Project><Import Project=\"../Directory.Build.props\" />"
            "<PropertyGroup><IsPackable>false</IsPackable></PropertyGroup>"
            "<Import Project=\"../Directory.Build.props\" /></Project>\n",
        )
        self.assertEqual(self.rules(), [])

    def test_import_relative_to_this_file_directory(self):
        self.conforming()
        self.write("Directory.Build.props", "<Project><PropertyGroup><IsPackable>false</IsPackable></PropertyGroup></Project>\n")
        self.write(
            "src/Directory.Build.props",
            "<Project><Import Project=\"$(MSBuildThisFileDirectory)..\\Directory.Build.props\" /></Project>\n",
        )
        self.assertEqual(self.rules(), [])

    def test_conditional_aot_counts(self):
        self.conforming()
        self.write(
            "Directory.Build.props",
            "<Project><PropertyGroup><IsAotCompatible Condition=\"'$(X)' == ''\">true</IsAotCompatible>"
            "<PackageValidationBaselineVersion>1.0.0</PackageValidationBaselineVersion></PropertyGroup></Project>\n",
        )
        self.assertEqual(self.rules(), [])

    def test_apps_tests_and_unpackable_projects_are_skipped(self):
        self.conforming()
        self.write("Directory.Build.props", "<Project />\n")
        os.remove(os.path.join(self.root, "src/Lib/Lib.csproj"))
        self.write("src/App/App.csproj", LIBRARY.replace("<TargetFramework>", "<OutputType>Exe</OutputType><TargetFramework>"))
        self.write("src/Tool/Tool.csproj", LIBRARY.replace("<TargetFramework>", "<IsPackable>false</IsPackable><TargetFramework>"))
        self.write("tests/Lib.Tests/Lib.Tests.csproj", LIBRARY)
        self.write("fixtures/Broken/Broken.csproj", LIBRARY)
        self.assertEqual(self.rules(), [])

    def test_template_content_is_skipped(self):
        self.conforming()
        self.write("Directory.Build.props", "<Project />\n")
        os.remove(os.path.join(self.root, "src/Lib/Lib.csproj"))
        self.write("content/za-clean/.template.config/template.json", "{}\n")
        self.write("content/za-clean/src/MyApp.Domain/MyApp.Domain.csproj", LIBRARY)
        self.write("content/za-classlib/.template.config/template.json", "{}\n")
        self.write("content/za-classlib/MyLib.csproj", LIBRARY)
        self.assertEqual(self.rules(), [])

    def test_library_next_to_template_content_still_counts(self):
        self.conforming()
        self.write("Directory.Build.props", "<Project />\n")
        self.write("content/za-clean/.template.config/template.json", "{}\n")
        self.write("content/za-clean/src/MyApp.Domain/MyApp.Domain.csproj", LIBRARY)
        self.assertEqual(self.rules(), ["aot", "package-validation"])

    def test_generator_needs_validation_but_not_aot(self):
        self.conforming()
        self.write("Directory.Build.props", "<Project />\n")
        os.remove(os.path.join(self.root, "src/Lib/Lib.csproj"))
        self.write("src/Lib.Generator/Lib.Generator.csproj", LIBRARY.replace("net10.0", "netstandard2.0"))
        self.assertEqual(self.rules(), ["package-validation"])

    def test_packages_without_build_output_are_skipped(self):
        self.conforming()
        self.write("Directory.Build.props", "<Project />\n")
        os.remove(os.path.join(self.root, "src/Lib/Lib.csproj"))
        self.write("src/Bundle/Bundle.csproj", LIBRARY.replace("<TargetFramework>", "<IncludeBuildOutput>false</IncludeBuildOutput><TargetFramework>"))
        self.write("src/Dev/Dev.csproj", LIBRARY.replace("<TargetFramework>", "<DevelopmentDependency>true</DevelopmentDependency><TargetFramework>"))
        self.assertEqual(self.rules(), [])

    def test_repo_without_dotnet_projects(self):
        self.write("AGENTS.md", AGENTS_OK)
        self.write("SECURITY.md", "x")
        self.assertEqual(self.rules(), [])


class ThemisTest(RepoTest):
    def test_package_reference_to_themis(self):
        self.conforming()
        self.write("src/Lib/Lib.csproj", LIBRARY.replace("</Project>", '<ItemGroup><PackageReference Include="Themis.NET.Client" Version="1.0.0" /></ItemGroup></Project>'))
        self.assertEqual(self.rules(), ["no-themis-reference"])

    def test_project_reference_to_themis(self):
        self.conforming()
        self.write("src/Lib/Lib.csproj", LIBRARY.replace("</Project>", '<ItemGroup><ProjectReference Include="..\\..\\..\\Themis.NET\\src\\Themis.NET\\Themis.NET.csproj" /></ItemGroup></Project>'))
        self.assertEqual(self.rules(), ["no-themis-reference"])

    def test_themis_repository_references_itself(self):
        self.conforming()
        self.write("src/Themis.NET/Themis.NET.csproj", LIBRARY)
        self.write("src/Themis.NET.Web/Themis.NET.Web.csproj", LIBRARY.replace("</Project>", '<ItemGroup><ProjectReference Include="../Themis.NET/Themis.NET.csproj" /></ItemGroup></Project>'))
        self.assertEqual(self.rules(), [])

    def test_name_that_only_starts_like_themis_is_not_a_reference(self):
        self.conforming()
        self.write("src/Lib/Lib.csproj", LIBRARY.replace("</Project>", '<ItemGroup><PackageReference Include="Themistocles" Version="1.0.0" /></ItemGroup></Project>'))
        self.assertEqual(self.rules(), [])

    def test_commented_reference_does_not_count(self):
        self.conforming()
        self.write("src/Lib/Lib.csproj", LIBRARY.replace("</Project>", '<!-- <ItemGroup><PackageReference Include="Themis.NET.Client" Version="1.0.0" /></ItemGroup> --></Project>'))
        self.assertEqual(self.rules(), [])

    def test_package_name_with_a_hyphen(self):
        self.conforming()
        self.write("src/Lib/Lib.csproj", LIBRARY.replace("</Project>", '<ItemGroup><PackageReference Include="Themis.NET.Client-Abstractions" Version="1.0.0" /></ItemGroup></Project>'))
        self.assertEqual(self.rules(), ["no-themis-reference"])

    def test_name_that_only_ends_like_themis_is_not_a_reference(self):
        self.conforming()
        self.write("src/Lib/Lib.csproj", LIBRARY.replace("</Project>", '<ItemGroup><PackageReference Include="Not-Themis.NET" Version="1.0.0" /></ItemGroup></Project>'))
        self.assertEqual(self.rules(), [])

    def test_project_file_whose_name_only_ends_like_themis_is_not_a_reference(self):
        self.conforming()
        for include in ("../Other+Themis.NET.Client.csproj", "../Other Themis.NET.Client.csproj", "..\\Other-Themis.NET.csproj"):
            with self.subTest(include=include):
                self.write("src/Lib/Lib.csproj", LIBRARY.replace("</Project>", '<ItemGroup><ProjectReference Include="%s" /></ItemGroup></Project>' % include))
                self.assertEqual(self.rules(), [])

    def test_project_reference_after_a_property(self):
        self.conforming()
        self.write("src/Lib/Lib.csproj", LIBRARY.replace("</Project>", '<ItemGroup><ProjectReference Include="$(ThemisDir)Themis.NET.Client.csproj" /></ItemGroup></Project>'))
        self.assertEqual(self.rules(), ["no-themis-reference"])

    def test_reference_in_an_item_list(self):
        self.conforming()
        for kind, include in (("PackageReference", "Other.Package;Themis.NET.Client"),
                              ("PackageReference", "Themis.NET.Client; Other.Package"),
                              ("ProjectReference", "../Other/Other.csproj;../Themis.NET/Themis.NET.csproj"),
                              ("ProjectReference", "../Themis.NET/Themis.NET.csproj;../Other/Other.csproj")):
            with self.subTest(include=include):
                self.write("src/Lib/Lib.csproj", LIBRARY.replace("</Project>", '<ItemGroup><%s Include="%s" /></ItemGroup></Project>' % (kind, include)))
                self.assertEqual(self.rules(), ["no-themis-reference"])

    def test_entity_in_a_file_name_is_not_a_separator(self):
        self.conforming()
        for include in ("../A&amp;Themis.NET.Client.csproj", "../A&#38;Themis.NET.Client.csproj"):
            with self.subTest(include=include):
                self.write("src/Lib/Lib.csproj", LIBRARY.replace("</Project>", '<ItemGroup><ProjectReference Include="%s" /></ItemGroup></Project>' % include))
                self.assertEqual(self.rules(), [])

    def test_item_list_with_an_entity_still_counts(self):
        self.conforming()
        self.write("src/Lib/Lib.csproj", LIBRARY.replace("</Project>", '<ItemGroup><ProjectReference Include="../A&amp;B/A&amp;B.csproj;../Themis.NET/Themis.NET.csproj" /></ItemGroup></Project>'))
        self.assertEqual(self.rules(), ["no-themis-reference"])

    def test_item_list_without_themis(self):
        self.conforming()
        self.write("src/Lib/Lib.csproj", LIBRARY.replace("</Project>", '<ItemGroup><PackageReference Include="Other.Package;Not-Themis.NET;Themistocles" /></ItemGroup></Project>'))
        self.assertEqual(self.rules(), [])

    def test_reference_in_a_test_or_sample_project(self):
        self.conforming()
        for folder in ("tests", "test", "fixtures", "samples", "sample", "benchmarks"):
            with self.subTest(folder=folder):
                self.write(folder + "/App/App.csproj", '<Project Sdk="Microsoft.NET.Sdk"><ItemGroup><PackageReference Include="Themis.NET.Client" Version="1.0.0" /></ItemGroup></Project>')
                self.assertEqual(self.rules(), ["no-themis-reference"])
                shutil.rmtree(os.path.join(self.root, folder))

    def test_reference_in_build_output_does_not_count(self):
        self.conforming()
        self.write("src/Lib/obj/Lib.csproj.nuget.g.props", '<Project><ItemGroup><PackageReference Include="Themis.NET.Client" /></ItemGroup></Project>')
        self.assertEqual(self.rules(), [])

class ContractTest(RepoTest):
    def test_contract_without_readme(self):
        self.conforming()
        self.write("docs/contract/openapi.json", "{}")
        self.assertEqual(self.rules(), ["contract"])

    def test_contract_with_readme(self):
        self.conforming()
        self.write("docs/contract/openapi.json", "{}")
        self.write("docs/contract/README.md", "# Contract\n")
        self.assertEqual(self.rules(), [])


class MainTest(RepoTest):
    def run_main(self, argv):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = pl.main(argv)
        return code, out.getvalue()

    def test_report_mode_warns_and_passes(self):
        self.write("AGENTS.md", "# nothing\n")
        code, out = self.run_main(["--root", self.root])
        self.assertEqual(code, 0)
        self.assertIn("::warning title=product-line agents-pointer::", out)

    def test_enforce_mode_fails(self):
        self.write("AGENTS.md", "# nothing\n")
        code, out = self.run_main(["--root", self.root, "--enforce"])
        self.assertEqual(code, 1)
        self.assertIn("::error title=product-line agents-pointer::", out)

    def test_clean_repo_passes_in_enforce_mode(self):
        self.conforming()
        code, out = self.run_main(["--root", self.root, "--enforce"])
        self.assertEqual(code, 0)
        self.assertIn("conforms", out)

    def test_missing_account_dir_is_ignored(self):
        self.conforming()
        code, _ = self.run_main(["--root", self.root, "--account-defaults", os.path.join(self.root, "nope")])
        self.assertEqual(code, 0)

    def test_bad_arguments(self):
        code, out = self.run_main(["--bogus"])
        self.assertEqual(code, 2)
        self.assertIn("usage", out)


if __name__ == "__main__":
    unittest.main()
