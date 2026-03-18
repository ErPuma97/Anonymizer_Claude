"""Application configuration models."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, Field


class OcrConfig(BaseModel):
    enabled: bool = True
    adaptive: bool = True
    language: str = "ita"
    min_confidence: int = 40
    dpi: int = 300


class DetectionConfig(BaseModel):
    patterns_enabled: bool = True
    ner_enabled: bool = True
    llm_enabled: bool = False
    entity_types: list[str] = Field(default_factory=lambda: [
        "PERSON", "ADDRESS", "EMAIL", "PHONE", "CODICE_FISCALE",
        "PARTITA_IVA", "IBAN", "DATE_OF_BIRTH", "PLACE_OF_BIRTH",
        "LICENSE_PLATE", "DOCUMENT_NUMBER", "POLICY_NUMBER",
    ])
    thresholds: dict[str, float] = Field(default_factory=lambda: {
        "strict": 0.3, "balanced": 0.5, "conservative": 0.7,
    })


class RedactionConfig(BaseModel):
    style: str = "black_box"
    color: list[float] = Field(default_factory=lambda: [0.0, 0.0, 0.0])
    show_label: bool = False
    placeholder_template: str = "[{entity_type}]"
    pseudonymize: bool = False


class VerificationConfig(BaseModel):
    enabled: bool = True
    check_text_leaks: bool = True
    check_metadata: bool = True
    check_annotations: bool = True
    check_form_fields: bool = True


class ReportingConfig(BaseModel):
    json_report: bool = True
    html_report: bool = True
    include_samples: bool = True


class OutputConfig(BaseModel):
    directory: str = "output"
    suffix: str = "_anonymized"
    batch_subdirectory: bool = True


class LoggingConfig(BaseModel):
    level: str = "INFO"
    file_enabled: bool = True
    file_path: str = "logs/anonymizer.log"
    structured: bool = True


class AppConfig(BaseModel):
    """Root application configuration."""

    policy_mode: str = "balanced"
    language: str = "it"
    ocr: OcrConfig = Field(default_factory=OcrConfig)
    detection: DetectionConfig = Field(default_factory=DetectionConfig)
    redaction: RedactionConfig = Field(default_factory=RedactionConfig)
    verification: VerificationConfig = Field(default_factory=VerificationConfig)
    reporting: ReportingConfig = Field(default_factory=ReportingConfig)
    output: OutputConfig = Field(default_factory=OutputConfig)
    logging: LoggingConfig = Field(default_factory=LoggingConfig)

    @classmethod
    def from_yaml(cls, path: str | Path) -> AppConfig:
        """Load configuration from YAML file."""
        with open(path, encoding="utf-8") as f:
            data = yaml.safe_load(f) or {}
        return cls(**data)

    @classmethod
    def load(cls, path: str | Path | None = None) -> AppConfig:
        """Load config from file if it exists, otherwise return defaults."""
        if path and Path(path).exists():
            return cls.from_yaml(path)
        default_path = Path("config.yaml")
        if default_path.exists():
            return cls.from_yaml(default_path)
        return cls()

    def get_threshold(self) -> float:
        """Get the confidence threshold for the current policy mode."""
        return self.detection.thresholds.get(self.policy_mode, 0.5)

    def to_yaml(self, path: str | Path) -> None:
        """Save configuration to YAML file."""
        with open(path, "w", encoding="utf-8") as f:
            yaml.dump(self.model_dump(), f, default_flow_style=False, allow_unicode=True)
