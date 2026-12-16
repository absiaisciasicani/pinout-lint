"""Integration and unit tests for STM32CubeMX pinout-lint."""

import csv
import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from textwrap import dedent


# Support running directly from a source checkout without installing the package.
SRC = Path(__file__).resolve().parents[1] / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from pinout_lint import (
    IocProject,
    LintIssue,
    PinConfig,
    diff_projects,
    lint_project,
    parse_ioc_file,
    parse_ioc_text,
    render_diff_markdown,
    render_lint_markdown,
    render_pinout_csv,
    render_pinout_markdown,
)
from pinout_lint.cli import main


CLEAN_IOC = dedent("""\
    #MicroXplorer Configuration settings - do not modify
    File.Version=6
    Mcu.Family=STM32F4
    Mcu.Name=STM32F401RETx
    Mcu.Package=LQFP64
    Mcu.IP0=I2C1
    Mcu.IP1=RCC
    Mcu.IP2=SYS
    Mcu.IP3=USART2
    Mcu.IPNb=4
    Mcu.Pin0=PA5
    Mcu.Pin1=PA13
    Mcu.Pin2=PA14
    Mcu.Pin3=PB8
    Mcu.Pin4=PB9
    Mcu.Pin5=PA2
    Mcu.Pin6=PA3
    Mcu.Pin7=VP_SYS_VS_Systick
    Mcu.PinsNb=8
    PA5.GPIOParameters=GPIO_Label,GPIO_Speed,GPIO_PuPd
    PA5.GPIO_Label=LD2
    PA5.GPIO_PuPd=GPIO_NOPULL
    PA5.GPIO_Speed=GPIO_SPEED_FREQ_LOW
    PA5.Locked=true
    PA5.Mode=Output_PP
    PA5.Signal=GPIO_Output
    PA13.Locked=true
    PA13.Mode=Serial_Wire
    PA13.Signal=SYS_JTMS-SWDIO
    PA14.Locked=true
    PA14.Mode=Serial_Wire
    PA14.Signal=SYS_JTCK-SWCLK
    PB8.GPIO_PuPd=GPIO_PULLUP
    PB8.Locked=true
    PB8.Mode=I2C
    PB8.Signal=I2C1_SCL
    PB9.GPIO_PuPd=GPIO_PULLUP
    PB9.Locked=true
    PB9.Mode=I2C
    PB9.Signal=I2C1_SDA
    PA2.Locked=true
    PA2.Mode=Asynchronous
    PA2.Signal=USART2_TX
    PA3.Locked=true
    PA3.Mode=Asynchronous
    PA3.Signal=USART2_RX
    VP_SYS_VS_Systick.Mode=SysTick
    VP_SYS_VS_Systick.Signal=SYS_VS_Systick
    ProjectManager.ProjectName=Nucleo_F401RE
    RCC.HCLKFreq_Value=84000000
    """)

DUPLICATE_IOC = CLEAN_IOC.replace(
    "Mcu.PinsNb=8", "Mcu.Pin8=PC13\nMcu.PinsNb=9"
) + dedent("""\
    PC13.GPIO_Label=LD2
    PC13.GPIO_PuPd=GPIO_PULLUP
    PC13.Locked=true
    PC13.Signal=GPIO_Input
    """)

WARNING_IOC = CLEAN_IOC.replace(
    "PB8.GPIO_PuPd=GPIO_PULLUP", "PB8.GPIO_PuPd=GPIO_NOPULL"
)

OLD_IOC = dedent("""\
    #MicroXplorer Configuration settings - do not modify
    Mcu.Family=STM32F4
    Mcu.Name=STM32F401RETx
    Mcu.Package=LQFP64
    Mcu.IP0=USART2
    Mcu.IP1=SYS
    Mcu.IP2=ADC1
    Mcu.IPNb=3
    Mcu.Pin0=PA5
    Mcu.Pin1=PA3
    Mcu.Pin2=PA2
    Mcu.Pin3=PA13
    Mcu.Pin4=PA0
    Mcu.PinsNb=5
    PA5.Signal=GPIO_Output
    PA5.GPIO_Label=STATUS_LED
    PA5.Mode=Output_PP
    PA5.GPIO_PuPd=GPIO_NOPULL
    PA5.GPIO_Speed=GPIO_SPEED_FREQ_LOW
    PA5.Locked=true
    PA3.Signal=USART2_RX
    PA3.Locked=true
    PA2.Signal=USART2_TX
    PA2.Locked=true
    PA13.Signal=SYS_JTMS-SWDIO
    PA13.Locked=true
    PA0.Signal=ADCx_IN0
    PA0.Locked=true
    """)

NEW_IOC = dedent("""\
    #MicroXplorer Configuration settings - do not modify
    Mcu.Family=STM32F4
    Mcu.Name=STM32F401RETx
    Mcu.Package=LQFP64
    Mcu.IP0=TIM3
    Mcu.IP1=I2C1
    Mcu.IP2=SYS
    Mcu.IPNb=3
    Mcu.Pin0=PB9
    Mcu.Pin1=PA13
    Mcu.Pin2=PB8
    Mcu.Pin3=PA5
    Mcu.Pin4=PA6
    Mcu.PinsNb=5
    PB9.Signal=I2C1_SDA
    PB9.GPIO_PuPd=GPIO_PULLUP
    PB9.Locked=true
    PB8.Signal=I2C1_SCL
    PB8.GPIO_PuPd=GPIO_PULLUP
    PB8.Locked=true
    PA13.Signal=SYS_JTMS-SWDIO
    PA13.Locked=true
    PA5.Signal=GPIO_Input
    PA5.GPIO_Label=USER_BUTTON
    PA5.Mode=Input
    PA5.GPIO_PuPd=GPIO_PULLUP
    PA5.GPIO_Speed=GPIO_SPEED_FREQ_HIGH
    PA5.Locked=false
    PA6.Signal=S_TIM3_CH1
    PA6.Locked=true
    """)

EXPORT_IOC = dedent('''\
    Mcu.Family=STM32F4
    Mcu.Name=STM32F401RETx
    Mcu.Package=LQFP64
    Mcu.Pin0=PB9
    Mcu.Pin1=PA5
    Mcu.PinsNb=2
    PB9.Signal=I2C1_SDA
    PB9.Mode=I2C
    PB9.GPIO_PuPd=GPIO_PULLUP
    PB9.Locked=true
    PA5.Signal=GPIO_Output
    PA5.GPIO_Label=LED, "Green" | A&B <点灯>
    PA5.Mode=Output_PP
    PA5.GPIO_PuPd=GPIO_NOPULL
    PA5.Locked=false
    ''')


class IocTestCase(unittest.TestCase):
    """Give each test its own filesystem and UTF-8 project fixtures."""

    def setUp(self):
        super().setUp()
        temporary_directory = tempfile.TemporaryDirectory()
        self.addCleanup(temporary_directory.cleanup)
        self.directory = Path(temporary_directory.name)
        self.clean = self.write_ioc("clean.ioc", CLEAN_IOC)
        self.duplicate = self.write_ioc("duplicate.ioc", DUPLICATE_IOC)
        self.warning = self.write_ioc("warning.ioc", WARNING_IOC)
        self.old = self.write_ioc("old.ioc", OLD_IOC)
        self.new = self.write_ioc("new.ioc", NEW_IOC)
        self.export = self.write_ioc("export.ioc", EXPORT_IOC)

    def write_ioc(self, name, content, encoding="utf-8"):
        path = self.directory / name
        path.write_bytes(content.encode(encoding))
        return path

    def parse_fixture(self, content):
        return parse_ioc_file(self.write_ioc("fixture.ioc", content))

    def assert_findings(self, project, expected):
        issues = lint_project(project)
        self.assertEqual(
            [(issue.rule_id, issue.severity, issue.pin) for issue in issues],
            expected,
        )
        return issues


def diff_section(diff, category, change):
    """Read the flat or grouped layouts supported by the Markdown formatter."""
    for key in (f"{change}_{category}", f"{category}_{change}"):
        if key in diff:
            return diff[key]
    return diff[category][change]


class ParsingTests(IocTestCase):
    def test_mcu_metadata_and_peripherals(self):
        project = parse_ioc_file(self.clean)
        self.assertIsInstance(project, IocProject)
        self.assertEqual(project.mcu_name, "STM32F401RETx")
        self.assertEqual(project.mcu_family, "STM32F4")
        self.assertEqual(project.package, "LQFP64")
        self.assertEqual(project.peripherals, ["I2C1", "RCC", "SYS", "USART2"])
        self.assertEqual(project.raw_properties["RCC.HCLKFreq_Value"], "84000000")
        self.assertEqual(
            project.raw_properties["ProjectManager.ProjectName"], "Nucleo_F401RE"
        )

    def test_pin_order_and_complete_gpio_configuration(self):
        project = parse_ioc_file(str(self.clean))
        self.assertEqual(
            list(project.pins),
            ["PA5", "PA13", "PA14", "PB8", "PB9", "PA2", "PA3", "VP_SYS_VS_Systick"],
        )
        self.assertEqual(
            project.pins["PA5"],
            PinConfig(
                pin="PA5",
                signal="GPIO_Output",
                label="LD2",
                mode="Output_PP",
                pull="GPIO_NOPULL",
                speed="GPIO_SPEED_FREQ_LOW",
                locked=True,
            ),
        )
        self.assertEqual(project.pins["PB8"].signal, "I2C1_SCL")
        self.assertEqual(project.pins["PB9"].pull, "GPIO_PULLUP")
        self.assertEqual(project.pins["PA2"].label, "")
        self.assertEqual(project.pins["PA3"].mode, "Asynchronous")
        self.assertEqual(project.pins["VP_SYS_VS_Systick"].signal, "SYS_VS_Systick")

    def test_utf8_bom_crlf_and_text_parser_agree(self):
        content = EXPORT_IOC.replace("\n", "\r\n")
        path = self.write_ioc("unicode.ioc", content, encoding="utf-8-sig")
        project = parse_ioc_file(path)
        self.assertEqual(project, parse_ioc_text("\ufeff" + content))
        self.assertEqual(project, parse_ioc_text(EXPORT_IOC))
        self.assertEqual(project.mcu_family, "STM32F4")
        self.assertIn("点灯", project.pins["PA5"].label)

    def test_numeric_indices_discovery_and_duplicate_pin_names(self):
        project = self.parse_fixture(dedent("""\
            Mcu.Pin10=PC13-ANTI_TAMP
            Mcu.Pin2=PB7
            Mcu.Pin1=PA0
            Mcu.Pin11=PB7
            Mcu.Pin12=
            Mcu.IP10=USART2
            Mcu.IP2=I2C1
            Mcu.IP1=ADC1
            Mcu.IP3=
            PC13-ANTI_TAMP.Signal=GPIO_Input
            PB7.GPIO_Label=SDA
            PD2_BOOT.Signal=GPIO_Input
            PE4.GPIO_Label=EXTRA
            PF1.UnknownProperty=ignored
            VP_UNINDEXED.Signal=SYS_VS_Systick
            """))
        self.assertEqual(
            list(project.pins), ["PA0", "PB7", "PC13-ANTI_TAMP", "PD2_BOOT", "PE4"]
        )
        self.assertEqual(project.peripherals, ["ADC1", "I2C1", "USART2"])
        self.assertEqual(project.pins["PA0"], PinConfig(pin="PA0"))
        self.assertEqual(project.pins["PB7"].label, "SDA")
        self.assertEqual(project.pins["PE4"].label, "EXTRA")
        self.assertIn("PF1.UnknownProperty", project.raw_properties)

    def test_comments_malformed_lines_whitespace_and_last_value_wins(self):
        project = self.parse_fixture(dedent("""\
            # Mcu.Name=comment
            ! Mcu.Family=comment

            malformed line
            =missing key
            Mcu.Name = obsolete
            Mcu.Name = STM32F401RETx
            PA5.GPIO_Label = old
            PA5.GPIO_Label = LED=GREEN
            Custom.Option = a=b=c
            Empty.Value =
            """))
        self.assertEqual(project.mcu_name, "STM32F401RETx")
        self.assertEqual(project.mcu_family, "")
        self.assertEqual(project.pins["PA5"].label, "LED=GREEN")
        self.assertEqual(project.raw_properties, {
            "Mcu.Name": "STM32F401RETx",
            "PA5.GPIO_Label": "LED=GREEN",
            "Custom.Option": "a=b=c",
            "Empty.Value": "",
        })

    def test_lock_value_variants(self):
        for value, expected in (
            ("true", True), ("TRUE", True), ("1", True), ("YeS", True),
            ("false", False), ("0", False), ("no", False), ("", False),
        ):
            with self.subTest(value=value):
                project = self.parse_fixture(f"PA5.Locked={value}\n")
                self.assertIs(project.pins["PA5"].locked, expected)

    def test_speed_frequency_fallback_and_speed_precedence(self):
        project = self.parse_fixture(dedent("""\
            PA5.GPIO_SpeedFreq=GPIO_SPEED_FREQ_MEDIUM
            PB6.GPIO_SpeedFreq=GPIO_SPEED_FREQ_HIGH
            PB6.GPIO_Speed=GPIO_SPEED_FREQ_LOW
            """))
        self.assertEqual(project.pins["PA5"].speed, "GPIO_SPEED_FREQ_MEDIUM")
        self.assertEqual(project.pins["PB6"].speed, "GPIO_SPEED_FREQ_LOW")

    def test_empty_project_and_missing_file(self):
        self.assertEqual(self.parse_fixture("\n# comment\n! comment\n"), IocProject())
        with self.assertRaises(FileNotFoundError):
            parse_ioc_file(self.directory / "missing.ioc")


class LintTests(IocTestCase):
    def test_clean_project_has_no_findings(self):
        self.assert_findings(parse_ioc_file(self.clean), [])

    def test_duplicate_label_is_an_error_on_both_pins(self):
        issues = self.assert_findings(parse_ioc_file(self.duplicate), [
            ("duplicate-label", "error", "PA5"),
            ("duplicate-label", "error", "PC13"),
        ])
        self.assertIn("LD2", issues[0].message)
        self.assertIn("PC13", issues[0].message)
        self.assertIn("PA5", issues[1].message)

    def test_three_duplicate_labels_name_all_other_pins_in_project_order(self):
        project = self.parse_fixture(DUPLICATE_IOC + dedent("""\
            PB2.Signal=GPIO_Output
            PB2.GPIO_Label=LD2
            PB2.Locked=true
            """))
        issues = self.assert_findings(project, [
            ("duplicate-label", "error", "PA5"),
            ("duplicate-label", "error", "PC13"),
            ("duplicate-label", "error", "PB2"),
        ])
        self.assertIn("PC13, PB2", issues[0].message)
        self.assertIn("PA5, PB2", issues[1].message)
        self.assertIn("PA5, PC13", issues[2].message)

    def test_empty_labels_and_virtual_pins_do_not_collide(self):
        project = self.parse_fixture(CLEAN_IOC + dedent("""\
            VP_SYS_VS_Systick.GPIO_Label=LD2
            VP_SYS_VS_Systick.Signal=GPIO_Output
            VP_SYS_VS_Systick.Locked=false
            PA2.GPIO_Label=
            PA3.GPIO_Label=
            """))
        self.assert_findings(project, [])

    def test_repurposed_swd_pins_warn_in_pin_order(self):
        content = CLEAN_IOC.replace("SYS_JTMS-SWDIO", "GPIO_Output").replace(
            "SYS_JTCK-SWCLK", "GPIO_Input"
        )
        project = self.parse_fixture(content + "PA13.GPIO_Label=LED\nPA14.GPIO_Label=KEY\n")
        issues = self.assert_findings(project, [
            ("debug-pin-repurposed", "warning", "PA13"),
            ("debug-pin-repurposed", "warning", "PA14"),
        ])
        self.assertIn("SYS_JTMS-SWDIO", issues[0].message)
        self.assertIn("GPIO_Output", issues[0].message)
        self.assertIn("SYS_JTCK-SWCLK", issues[1].message)
        self.assertIn("GPIO_Input", issues[1].message)

    def test_debug_pin_suffixes_and_inactive_pins(self):
        project = self.parse_fixture(dedent("""\
            Mcu.Pin0=PA13-JTMS-SWDIO
            Mcu.Pin1=PA14_JTCK-SWCLK
            Mcu.Pin2=PC13
            PA13-JTMS-SWDIO.Signal=USART1_TX
            PA13-JTMS-SWDIO.Locked=true
            PA14_JTCK-SWCLK.Signal=SYS_JTCK-SWCLK
            PA14_JTCK-SWCLK.Locked=true
            PC13.Locked=false
            """))
        self.assert_findings(project, [
            ("debug-pin-repurposed", "warning", "PA13-JTMS-SWDIO"),
        ])
        self.assert_findings(self.parse_fixture("Mcu.Pin0=PA13\nMcu.Pin1=PA14\n"), [])

    def test_i2c_missing_pullup_variants(self):
        for signal, pull in (
            ("I2C1_SCL", "GPIO_NOPULL"),
            ("I2C2_SDA", "NOPULL"),
            ("i2c3_sda", "gpio_nopull"),
            ("I2C_SCL", "nopull"),
        ):
            with self.subTest(signal=signal, pull=pull):
                project = self.parse_fixture(
                    f"PB8.Signal={signal}\nPB8.GPIO_PuPd={pull}\nPB8.Locked=true\n"
                )
                issues = self.assert_findings(project, [
                    ("i2c-no-pullup", "warning", "PB8"),
                ])
                self.assertIn(signal, issues[0].message)
                self.assertIn("external pull-ups", issues[0].message)

    def test_i2c_warning_requires_explicit_no_pull_and_i2c_signal(self):
        for signal, pull in (
            ("I2C1_SCL", "GPIO_PULLUP"),
            ("I2C1_SDA", ""),
            ("USART2_TX", "GPIO_NOPULL"),
            ("SPI1_SCK", "NOPULL"),
        ):
            with self.subTest(signal=signal, pull=pull):
                project = self.parse_fixture(
                    f"PB8.Signal={signal}\nPB8.GPIO_PuPd={pull}\nPB8.Locked=true\n"
                )
                self.assert_findings(project, [])

    def test_multiple_rules_preserve_pin_and_rule_order(self):
        project = self.parse_fixture(dedent("""\
            Mcu.Pin0=PA13
            Mcu.Pin1=PB9
            PA13.Signal=GPIO_Output
            PA13.Locked=false
            PB9.Signal=I2C1_SDA
            PB9.GPIO_PuPd=GPIO_NOPULL
            """))
        self.assert_findings(project, [
            ("debug-pin-repurposed", "warning", "PA13"),
            ("unlabeled-gpio", "info", "PA13"),
            ("unlocked-pin", "info", "PA13"),
            ("unlocked-pin", "info", "PB9"),
            ("i2c-no-pullup", "warning", "PB9"),
        ])


class DiffTests(IocTestCase):
    def setUp(self):
        super().setUp()
        self.before = parse_ioc_file(self.old)
        self.after = parse_ioc_file(self.new)

    def assert_no_changes(self, diff):
        for category in ("pins", "peripherals"):
            for change in ("added", "removed"):
                self.assertEqual(diff_section(diff, category, change), [])
        self.assertEqual(diff_section(diff, "pins", "changed"), {})

    def test_added_removed_pins_and_peripherals_are_sorted(self):
        diff = diff_projects(self.before, self.after)
        self.assertEqual(diff_section(diff, "pins", "added"), ["PA6", "PB8", "PB9"])
        self.assertEqual(diff_section(diff, "pins", "removed"), ["PA0", "PA2", "PA3"])
        self.assertEqual(diff_section(diff, "peripherals", "added"), ["I2C1", "TIM3"])
        self.assertEqual(diff_section(diff, "peripherals", "removed"), ["ADC1", "USART2"])

    def test_changed_pin_reports_only_modified_fields_with_old_and_new_values(self):
        diff = diff_projects(self.before, self.after)
        self.assertEqual(diff_section(diff, "pins", "changed"), {
            "PA5": {
                "signal": {"old": "GPIO_Output", "new": "GPIO_Input"},
                "label": {"old": "STATUS_LED", "new": "USER_BUTTON"},
                "mode": {"old": "Output_PP", "new": "Input"},
                "pull": {"old": "GPIO_NOPULL", "new": "GPIO_PULLUP"},
                "speed": {
                    "old": "GPIO_SPEED_FREQ_LOW", "new": "GPIO_SPEED_FREQ_HIGH"
                },
                "locked": {"old": True, "new": False},
            },
        })

    def test_cleared_label_does_not_report_unchanged_fields(self):
        revised = self.parse_fixture(OLD_IOC.replace("PA5.GPIO_Label=STATUS_LED", ""))
        diff = diff_projects(self.before, revised)
        self.assertEqual(diff_section(diff, "pins", "changed"), {
            "PA5": {"label": {"old": "STATUS_LED", "new": ""}},
        })

    def test_identical_projects_have_no_changes(self):
        self.assert_no_changes(diff_projects(self.before, parse_ioc_file(self.old)))
        self.assert_no_changes(diff_projects(IocProject(), IocProject()))

    def test_pin_and_peripheral_reordering_and_metadata_are_ignored(self):
        revised = self.parse_fixture(OLD_IOC + dedent("""\
            Mcu.Pin0=PA3
            Mcu.Pin1=PA5
            Mcu.IP0=SYS
            Mcu.IP1=USART2
            ProjectManager.ProjectName=Renamed
            """))
        self.assertNotEqual(list(self.before.pins), list(revised.pins))
        self.assertNotEqual(self.before.peripherals, revised.peripherals)
        self.assert_no_changes(diff_projects(self.before, revised))

    def test_reverse_diff_swaps_membership_and_field_values(self):
        forward = diff_projects(self.before, self.after)
        reverse = diff_projects(self.after, self.before)
        for category in ("pins", "peripherals"):
            self.assertEqual(
                diff_section(forward, category, "added"),
                diff_section(reverse, category, "removed"),
            )
            self.assertEqual(
                diff_section(forward, category, "removed"),
                diff_section(reverse, category, "added"),
            )
        self.assertEqual(
            diff_section(reverse, "pins", "changed")["PA5"]["locked"],
            {"old": False, "new": True},
        )

    def test_diff_markdown_contains_pins_peripherals_and_escaped_values(self):
        report = render_diff_markdown(diff_projects(self.before, self.after))
        self.assertTrue(report.startswith("# "))
        for value in ("PA5", "PA6", "PB8", "PA0", "USART2", "I2C1", "ADC1", "TIM3"):
            with self.subTest(value=value):
                self.assertIn(value, report)
        self.assertIn(r"STATUS\_LED", report)
        self.assertIn(r"USER\_BUTTON", report)
        self.assertIn("Yes", report)
        self.assertIn("No", report)

    def test_diff_markdown_marks_cleared_values(self):
        revised = self.parse_fixture(OLD_IOC.replace("PA5.GPIO_Label=STATUS_LED", ""))
        report = render_diff_markdown(diff_projects(self.before, revised))
        self.assertIn("PA5", report)
        self.assertIn("(empty)", report)


class FormatterTests(IocTestCase):
    def test_markdown_metadata_table_escaping_and_pin_order(self):
        project = parse_ioc_file(self.export)
        expected = (
            "# MCU Pinout\n\n"
            "- **MCU:** STM32F401RETx\n"
            "- **Family:** STM32F4\n"
            "- **Package:** LQFP64\n"
            "- **Pins:** 2\n\n"
            "| Pin | Signal | Label | Mode | Pull | Locked |\n"
            "| --- | --- | --- | --- | --- | --- |\n"
            "| PB9 | I2C1\\_SDA |  | I2C | GPIO\\_PULLUP | Yes |\n"
            '| PA5 | GPIO\\_Output | LED, "Green" \\| A&amp;B &lt;点灯&gt; '
            "| Output\\_PP | GPIO\\_NOPULL | No |\n"
        )
        self.assertEqual(render_pinout_markdown(project), expected)

    def test_markdown_escapes_special_characters_and_multiline_cells(self):
        project = parse_ioc_file(self.export)
        project.pins["PA5"].label = "A\\B | `code` *x* [y] ~z~\r\nnext\rfinal"
        report = render_pinout_markdown(project)
        self.assertIn(
            r"A\\B \| \`code\` \*x\* \[y\] \~z\~<br>next<br>final", report
        )
        self.assertNotIn("\r", report)

    def test_csv_header_quoting_unicode_line_endings_and_lock_values(self):
        project = parse_ioc_file(self.export)
        result = render_pinout_csv(project)
        expected = (
            "Pin,Signal,Label,Mode,Pull,Locked\r\n"
            "PB9,I2C1_SDA,,I2C,GPIO_PULLUP,Yes\r\n"
            'PA5,GPIO_Output,"LED, ""Green"" | A&B <点灯>",Output_PP,GPIO_NOPULL,No\r\n'
        )
        self.assertEqual(result, expected)
        rows = list(csv.reader(io.StringIO(result, newline="")))
        self.assertEqual(rows, [
            ["Pin", "Signal", "Label", "Mode", "Pull", "Locked"],
            ["PB9", "I2C1_SDA", "", "I2C", "GPIO_PULLUP", "Yes"],
            ["PA5", "GPIO_Output", 'LED, "Green" | A&B <点灯>', "Output_PP", "GPIO_NOPULL", "No"],
        ])

    def test_csv_round_trips_embedded_newlines(self):
        project = parse_ioc_file(self.export)
        label = 'LED, "green"\r\nsecond line'
        project.pins["PA5"].label = label
        rows = list(csv.reader(io.StringIO(render_pinout_csv(project), newline="")))
        self.assertEqual(len(rows), 3)
        self.assertEqual(rows[2][2], label)

    def test_empty_project_exports_headers_and_unknown_metadata(self):
        project = self.parse_fixture("")
        report = render_pinout_markdown(project)
        for field in ("MCU", "Family", "Package"):
            self.assertIn(f"- **{field}:** Unknown", report)
        self.assertIn("- **Pins:** 0", report)
        self.assertEqual(report.count("\n|"), 2)
        self.assertEqual(
            render_pinout_csv(project), "Pin,Signal,Label,Mode,Pull,Locked\r\n"
        )

    def test_lint_markdown_empty_report(self):
        self.assertEqual(
            render_lint_markdown([]), "# Pinout Lint Report\n\nNo issues found.\n"
        )

    def test_lint_markdown_counts_order_and_escaping(self):
        findings = [
            LintIssue("i2c-no-pullup", "warning", "PB8", "I2C1_SCL | check <pull>"),
            LintIssue("duplicate-label", "error", "PA5", "LED_A & LED_B"),
            LintIssue("duplicate-label", "error", "PC13", "LED_A & LED_B"),
            LintIssue("unlocked-pin", "info", "PA2", "Unlocked"),
        ]
        report = render_lint_markdown(findings)
        self.assertTrue(report.startswith("# Pinout Lint Report\n\n"))
        self.assertIn("**Total issues:** 4 (error: 2, info: 1, warning: 1)", report)
        self.assertIn("| Severity | Rule | Pin | Message |", report)
        self.assertIn(r"I2C1\_SCL \| check &lt;pull&gt;", report)
        self.assertIn(r"LED\_A &amp; LED\_B", report)
        self.assertLess(report.index("PB8"), report.index("PA5"))
        self.assertLess(report.index("PA5"), report.index("PC13"))
        self.assertLess(report.index("PC13"), report.index("PA2"))
        self.assertTrue(report.endswith("\n"))


class CliTests(IocTestCase):
    def run_cli(self, *args):
        stdout = io.StringIO()
        stderr = io.StringIO()
        with redirect_stdout(stdout), redirect_stderr(stderr):
            try:
                status = main([str(arg) for arg in args])
            except SystemExit as exc:
                status = exc.code
        return status, stdout.getvalue(), stderr.getvalue()

    def test_lint_clean_project_exits_zero_even_in_strict_mode(self):
        for flags in ((), ("--strict",)):
            with self.subTest(flags=flags):
                status, output, errors = self.run_cli("lint", self.clean, *flags)
                self.assertEqual(status, 0, errors)
                self.assertEqual(errors, "")
                self.assertIn("No issues found.", output)

    def test_lint_duplicate_label_exits_one(self):
        for flags in ((), ("--strict",)):
            with self.subTest(flags=flags):
                status, output, errors = self.run_cli("lint", self.duplicate, *flags)
                self.assertEqual(status, 1, errors)
                self.assertIn("duplicate-label", output)
                self.assertIn("PA5", output)
                self.assertIn("PC13", output)

    def test_lint_warning_only_fails_in_strict_mode(self):
        for flags, expected in (((), 0), (("--strict",), 1)):
            with self.subTest(flags=flags):
                status, output, errors = self.run_cli("lint", self.warning, *flags)
                self.assertEqual(status, expected, errors)
                self.assertIn("i2c-no-pullup", output)
                self.assertIn("PB8", output)

    def test_lint_information_only_is_successful_in_strict_mode(self):
        path = self.write_ioc("info.ioc", "PA5.Signal=GPIO_Output\n")
        status, output, errors = self.run_cli("lint", path, "--strict")
        self.assertEqual(status, 0, errors)
        self.assertIn("unlabeled-gpio", output)
        self.assertIn("unlocked-pin", output)

    def test_lint_json_preserves_failure_status_and_is_valid_json(self):
        status, output, errors = self.run_cli("lint", self.duplicate, "--json")
        self.assertEqual(status, 1, errors)
        self.assertEqual(errors, "")
        payload = json.loads(output)
        issues = payload["issues"] if isinstance(payload, dict) else payload
        self.assertEqual(
            [(issue["rule_id"], issue["severity"], issue["pin"]) for issue in issues],
            [("duplicate-label", "error", "PA5"), ("duplicate-label", "error", "PC13")],
        )

    def test_export_default_markdown_and_explicit_formats_exit_zero(self):
        project = parse_ioc_file(self.export)
        for flags, expected in (
            ((), render_pinout_markdown(project)),
            (("--format", "md"), render_pinout_markdown(project)),
            (("--format", "csv"), render_pinout_csv(project)),
        ):
            with self.subTest(flags=flags):
                status, output, errors = self.run_cli("export", self.export, *flags)
                self.assertEqual(status, 0, errors)
                self.assertEqual(errors, "")
                self.assertEqual(output, expected)

    def test_export_csv_output_file_preserves_utf8_and_crlf(self):
        destination = self.directory / "pinout report.csv"
        status, output, errors = self.run_cli(
            "export", self.export, "--format", "csv", "--output", destination
        )
        self.assertEqual(status, 0, errors)
        self.assertEqual(output, "")
        self.assertEqual(errors, "")
        expected = render_pinout_csv(parse_ioc_file(self.export))
        self.assertEqual(destination.read_bytes(), expected.encode("utf-8"))

    def test_export_json_exits_zero_and_contains_project_data(self):
        status, output, errors = self.run_cli("export", self.export, "--format", "json")
        self.assertEqual(status, 0, errors)
        self.assertEqual(errors, "")
        payload = json.loads(output)
        self.assertEqual(payload["mcu_name"], "STM32F401RETx")
        self.assertEqual(payload["pins"]["PB9"]["signal"], "I2C1_SDA")
        self.assertIs(payload["pins"]["PA5"]["locked"], False)
        self.assertIn("点灯", payload["pins"]["PA5"]["label"])

    def test_diff_identical_projects_exits_zero(self):
        status, output, errors = self.run_cli("diff", self.old, self.old)
        self.assertEqual(status, 0, errors)
        self.assertEqual(errors, "")
        project = parse_ioc_file(self.old)
        self.assertEqual(output, render_diff_markdown(diff_projects(project, project)))

    def test_diff_changed_projects_exits_zero_and_renders_markdown(self):
        status, output, errors = self.run_cli("diff", self.old, self.new)
        self.assertEqual(status, 0, errors)
        self.assertEqual(errors, "")
        expected = diff_projects(parse_ioc_file(self.old), parse_ioc_file(self.new))
        self.assertEqual(output, render_diff_markdown(expected))
        self.assertIn("PA5", output)
        self.assertIn("I2C1", output)

    def test_diff_json_stdout_and_output_file_match_library_result(self):
        expected = diff_projects(parse_ioc_file(self.old), parse_ioc_file(self.new))
        status, output, errors = self.run_cli("diff", self.old, self.new, "--json")
        self.assertEqual(status, 0, errors)
        self.assertEqual(json.loads(output), expected)
        destination = self.directory / "changes.json"
        status, output, errors = self.run_cli(
            "diff", self.old, self.new, "--json", "--output", destination
        )
        self.assertEqual(status, 0, errors)
        self.assertEqual(output, "")
        self.assertEqual(errors, "")
        self.assertEqual(json.loads(destination.read_text(encoding="utf-8")), expected)

    def test_missing_input_files_return_nonzero_with_diagnostics(self):
        missing = self.directory / "missing.ioc"
        for args in (
            ("lint", missing),
            ("export", missing),
            ("diff", missing, self.new),
            ("diff", self.old, missing),
        ):
            with self.subTest(args=args):
                status, output, errors = self.run_cli(*args)
                self.assertIsInstance(status, int)
                self.assertNotEqual(status, 0)
                self.assertEqual(output, "")
                self.assertIn(missing.name, errors)

    def test_invalid_arguments_exit_two(self):
        for args in (
            (),
            ("unknown",),
            ("lint",),
            ("lint", self.clean, "--invalid"),
            ("export", self.clean, "--format", "xml"),
            ("diff", self.old),
        ):
            with self.subTest(args=args):
                status, output, errors = self.run_cli(*args)
                self.assertEqual(status, 2)
                self.assertEqual(output, "")
                self.assertIn("usage:", errors.lower())


if __name__ == "__main__":
    unittest.main()
