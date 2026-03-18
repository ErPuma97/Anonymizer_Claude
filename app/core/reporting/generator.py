"""Report generation in JSON and HTML formats."""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.models.config import AppConfig
from app.models.entities import Entity, RedactionPlan
from app.core.verification.verifier import VerificationResult
from app.utils.hashing import sha256_file

logger = logging.getLogger(__name__)

_HTML_TEMPLATE = """\
<!DOCTYPE html>
<html lang="it">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>PDF Anonymizer - Report</title>
    <style>
        * { margin: 0; padding: 0; box-sizing: border-box; }
        body { font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif;
               background: #f5f5f5; color: #333; line-height: 1.6; }
        .container { max-width: 900px; margin: 0 auto; padding: 20px; }
        h1 { color: #1a237e; margin-bottom: 10px; }
        h2 { color: #283593; margin: 20px 0 10px; border-bottom: 2px solid #c5cae9; padding-bottom: 5px; }
        .summary { background: #fff; padding: 20px; border-radius: 8px;
                   box-shadow: 0 2px 4px rgba(0,0,0,0.1); margin-bottom: 20px; }
        .summary-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 15px; }
        .stat { padding: 15px; border-radius: 6px; text-align: center; }
        .stat-value { font-size: 2em; font-weight: bold; }
        .stat-label { font-size: 0.9em; color: #666; }
        .stat-ok { background: #e8f5e9; color: #2e7d32; }
        .stat-warn { background: #fff3e0; color: #e65100; }
        .stat-error { background: #ffebee; color: #c62828; }
        .stat-info { background: #e3f2fd; color: #1565c0; }
        table { width: 100%%; border-collapse: collapse; background: #fff;
                border-radius: 8px; overflow: hidden; box-shadow: 0 2px 4px rgba(0,0,0,0.1); }
        th { background: #1a237e; color: #fff; padding: 12px 15px; text-align: left; }
        td { padding: 10px 15px; border-bottom: 1px solid #eee; }
        tr:hover td { background: #f5f5f5; }
        .badge { display: inline-block; padding: 2px 8px; border-radius: 12px;
                 font-size: 0.8em; font-weight: bold; }
        .badge-pattern { background: #e8eaf6; color: #283593; }
        .badge-ner { background: #fce4ec; color: #880e4f; }
        .badge-ok { background: #e8f5e9; color: #2e7d32; }
        .badge-fail { background: #ffebee; color: #c62828; }
        .verification { padding: 15px; border-radius: 8px; margin: 10px 0; }
        .verification-pass { background: #e8f5e9; border-left: 4px solid #4caf50; }
        .verification-fail { background: #ffebee; border-left: 4px solid #f44336; }
        .issue { padding: 8px 12px; margin: 5px 0; border-radius: 4px; }
        .issue-critical { background: #ffebee; border-left: 3px solid #f44336; }
        .issue-warning { background: #fff3e0; border-left: 3px solid #ff9800; }
        .footer { text-align: center; color: #999; font-size: 0.85em; margin-top: 30px; }
    </style>
</head>
<body>
<div class="container">
    <h1>PDF Anonymizer Report</h1>
    <p>Generated: %(timestamp)s</p>

    <h2>Summary</h2>
    <div class="summary">
        <div class="summary-grid">
            <div class="stat stat-info">
                <div class="stat-value">%(total_entities)d</div>
                <div class="stat-label">Entities Detected</div>
            </div>
            <div class="stat stat-info">
                <div class="stat-value">%(total_redacted)d</div>
                <div class="stat-label">Entities Redacted</div>
            </div>
            <div class="stat %(verification_class)s">
                <div class="stat-value">%(verification_status)s</div>
                <div class="stat-label">Verification</div>
            </div>
            <div class="stat stat-info">
                <div class="stat-value">%(policy_mode)s</div>
                <div class="stat-label">Policy Mode</div>
            </div>
        </div>
    </div>

    <h2>File Information</h2>
    <div class="summary">
        <table>
            <tr><td><strong>Input File</strong></td><td>%(input_file)s</td></tr>
            <tr><td><strong>Output File</strong></td><td>%(output_file)s</td></tr>
            <tr><td><strong>Input Hash (SHA-256)</strong></td><td><code>%(input_hash)s</code></td></tr>
            <tr><td><strong>Output Hash (SHA-256)</strong></td><td><code>%(output_hash)s</code></td></tr>
        </table>
    </div>

    <h2>Entities by Type</h2>
    <div class="summary">
        <table>
            <tr><th>Type</th><th>Count</th></tr>
            %(entities_by_type_rows)s
        </table>
    </div>

    <h2>Detected Entities</h2>
    <table>
        <tr>
            <th>Page</th><th>Type</th><th>Text</th>
            <th>Confidence</th><th>Source</th><th>Action</th>
        </tr>
        %(entity_rows)s
    </table>

    <h2>Verification</h2>
    <div class="verification %(verification_div_class)s">
        <strong>%(verification_title)s</strong>
        <p>Checks performed: %(checks_list)s</p>
        %(issues_html)s
    </div>

    <div class="footer">
        <p>Generated by PDF Anonymizer v1.0.0</p>
    </div>
</div>
</body>
</html>
"""


class ReportGenerator:
    """Generate audit reports in JSON and HTML formats."""

    def __init__(self, config: AppConfig | None = None):
        self.config = config or AppConfig()

    def generate(
        self,
        input_path: str | Path,
        output_path: str | Path,
        entities: list[Entity],
        plan: RedactionPlan,
        verification: VerificationResult,
        report_dir: str | Path | None = None,
    ) -> dict[str, Path]:
        """Generate reports and return paths to generated files."""
        input_path = Path(input_path)
        output_path = Path(output_path)

        if report_dir:
            report_dir = Path(report_dir)
        else:
            report_dir = output_path.parent

        report_dir.mkdir(parents=True, exist_ok=True)
        base_name = input_path.stem

        generated: dict[str, Path] = {}
        report_data = self._build_report_data(
            input_path, output_path, entities, plan, verification
        )

        if self.config.reporting.json_report:
            json_path = report_dir / f"{base_name}_report.json"
            self._write_json_report(report_data, json_path)
            generated["json"] = json_path

        if self.config.reporting.html_report:
            html_path = report_dir / f"{base_name}_report.html"
            self._write_html_report(report_data, html_path)
            generated["html"] = html_path

        return generated

    def _build_report_data(
        self,
        input_path: Path,
        output_path: Path,
        entities: list[Entity],
        plan: RedactionPlan,
        verification: VerificationResult,
    ) -> dict[str, Any]:
        """Build the report data structure."""
        input_hash = sha256_file(input_path) if input_path.exists() else "N/A"
        output_hash = sha256_file(output_path) if output_path.exists() else "N/A"

        entity_list = []
        for e in entities:
            entry: dict[str, Any] = {
                "type": e.entity_type.value,
                "confidence": round(e.confidence, 3),
                "page": e.page_number + 1,
                "source": e.source.value,
                "action": e.action.value,
                "valid": e.is_valid,
            }
            if self.config.reporting.include_samples:
                entry["text"] = e.text
                entry["context_before"] = e.context_before
                entry["context_after"] = e.context_after
            else:
                entry["text"] = f"[{e.entity_type.value}]"
            entity_list.append(entry)

        return {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "input_file": str(input_path),
            "output_file": str(output_path),
            "input_hash": input_hash,
            "output_hash": output_hash,
            "policy_mode": plan.policy_mode,
            "total_entities": len(entities),
            "total_redacted": plan.total_entities,
            "entities_by_type": plan.entities_by_type,
            "entities": entity_list,
            "verification": {
                "passed": verification.passed,
                "checks_performed": verification.checks_performed,
                "issues": [
                    {
                        "severity": i.severity,
                        "category": i.category,
                        "description": i.description,
                        "page": i.page_number,
                    }
                    for i in verification.issues
                ],
                "residual_entities_found": verification.residual_entities_found,
            },
        }

    def _write_json_report(self, data: dict[str, Any], path: Path) -> None:
        """Write JSON report."""
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        logger.info("JSON report written: %s", path)

    def _write_html_report(self, data: dict[str, Any], path: Path) -> None:
        """Write HTML report."""
        # Entity type rows
        type_rows = ""
        for etype, count in sorted(data["entities_by_type"].items()):
            type_rows += f"<tr><td>{etype}</td><td>{count}</td></tr>\n"

        # Entity detail rows
        entity_rows = ""
        for e in data["entities"]:
            source_class = "badge-pattern" if e["source"] == "pattern" else "badge-ner"
            text_display = e["text"] if len(e["text"]) <= 40 else e["text"][:37] + "..."
            entity_rows += (
                f'<tr><td>{e["page"]}</td>'
                f'<td>{e["type"]}</td>'
                f"<td>{text_display}</td>"
                f'<td>{e["confidence"]:.0%}</td>'
                f'<td><span class="badge {source_class}">{e["source"]}</span></td>'
                f'<td>{e["action"]}</td></tr>\n'
            )

        # Verification
        v = data["verification"]
        v_passed = v["passed"]
        verification_class = "stat-ok" if v_passed else "stat-error"
        verification_status = "PASSED" if v_passed else "FAILED"
        verification_div_class = "verification-pass" if v_passed else "verification-fail"
        verification_title = (
            "All checks passed" if v_passed
            else f'{len(v["issues"])} issues found'
        )

        issues_html = ""
        for issue in v["issues"]:
            issue_class = (
                "issue-critical" if issue["severity"] == "critical"
                else "issue-warning"
            )
            issues_html += (
                f'<div class="issue {issue_class}">'
                f'<strong>[{issue["severity"].upper()}]</strong> '
                f'{issue["description"]}</div>\n'
            )

        html = _HTML_TEMPLATE % {
            "timestamp": data["timestamp"],
            "total_entities": data["total_entities"],
            "total_redacted": data["total_redacted"],
            "verification_class": verification_class,
            "verification_status": verification_status,
            "policy_mode": data["policy_mode"],
            "input_file": Path(data["input_file"]).name,
            "output_file": Path(data["output_file"]).name,
            "input_hash": data["input_hash"],
            "output_hash": data["output_hash"],
            "entities_by_type_rows": type_rows,
            "entity_rows": entity_rows,
            "verification_div_class": verification_div_class,
            "verification_title": verification_title,
            "checks_list": ", ".join(v["checks_performed"]),
            "issues_html": issues_html or "<p>No issues found.</p>",
        }

        with open(path, "w", encoding="utf-8") as f:
            f.write(html)
        logger.info("HTML report written: %s", path)
