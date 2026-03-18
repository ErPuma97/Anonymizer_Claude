"""Main application window."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path
from typing import Any

from PySide6.QtCore import QThread, Signal, Qt, QMimeData
from PySide6.QtGui import QDragEnterEvent, QDropEvent, QFont, QIcon, QAction
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QSplitter,
    QStatusBar,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from app.models.config import AppConfig
from app.services.pipeline import AnonymizationPipeline, PipelineResult


class WorkerThread(QThread):
    """Background worker for pipeline operations."""

    progress = Signal(str, float)  # stage, percentage
    finished = Signal(object)  # PipelineResult or list[PipelineResult]
    error = Signal(str)
    log_message = Signal(str)

    def __init__(
        self,
        pipeline: AnonymizationPipeline,
        files: list[str],
        output_dir: str | None = None,
        analyze_only: bool = False,
    ):
        super().__init__()
        self.pipeline = pipeline
        self.files = files
        self.output_dir = output_dir
        self.analyze_only = analyze_only

    def run(self) -> None:
        try:
            if self.analyze_only and len(self.files) == 1:
                result = self.pipeline.analyze_only(
                    self.files[0],
                    progress_callback=self._on_progress,
                )
                self.finished.emit(result)
            elif len(self.files) == 1:
                result = self.pipeline.process_file(
                    self.files[0],
                    self.output_dir,
                    progress_callback=self._on_progress,
                )
                self.finished.emit(result)
            else:
                results = self.pipeline.process_batch(
                    self.files,
                    self.output_dir,
                    progress_callback=self._on_batch_progress,
                )
                self.finished.emit(results)
        except Exception as e:
            self.error.emit(str(e))

    def _on_progress(self, stage: str, pct: float) -> None:
        self.progress.emit(stage, pct)
        self.log_message.emit(f"{stage} ({pct:.0%})")

    def _on_batch_progress(
        self, filename: str, idx: int, total: int, pct: float
    ) -> None:
        overall = (idx + pct) / total
        self.progress.emit(f"{filename}: {pct:.0%}", overall)


class MainWindow(QMainWindow):
    """Main application window for PDF Anonymizer."""

    def __init__(self, config: AppConfig):
        super().__init__()
        self.config = config
        self.pipeline = AnonymizationPipeline(config)
        self.current_result: PipelineResult | None = None
        self.worker: WorkerThread | None = None

        self.setWindowTitle("PDF Sensitive Data Anonymizer")
        self.setMinimumSize(1000, 700)
        self.setAcceptDrops(True)

        self._setup_ui()
        self._setup_menu()
        self._setup_statusbar()

    def _setup_ui(self) -> None:
        """Build the main UI layout."""
        central = QWidget()
        self.setCentralWidget(central)
        main_layout = QHBoxLayout(central)

        # Left panel: files + settings
        left_panel = QWidget()
        left_layout = QVBoxLayout(left_panel)
        left_layout.setContentsMargins(5, 5, 5, 5)

        # File selection
        file_group = QGroupBox("PDF Files")
        file_layout = QVBoxLayout(file_group)

        btn_layout = QHBoxLayout()
        self.btn_add = QPushButton("Select PDF(s)")
        self.btn_add.clicked.connect(self._select_files)
        btn_layout.addWidget(self.btn_add)

        self.btn_clear = QPushButton("Clear")
        self.btn_clear.clicked.connect(self._clear_files)
        btn_layout.addWidget(self.btn_clear)
        file_layout.addLayout(btn_layout)

        self.file_list = QTextEdit()
        self.file_list.setReadOnly(True)
        self.file_list.setMaximumHeight(120)
        self.file_list.setPlaceholderText("Drag & drop PDF files here or click 'Select PDF(s)'")
        file_layout.addWidget(self.file_list)
        left_layout.addWidget(file_group)

        # Settings
        settings_group = QGroupBox("Settings")
        settings_layout = QVBoxLayout(settings_group)

        # Policy mode
        mode_layout = QHBoxLayout()
        mode_layout.addWidget(QLabel("Mode:"))
        self.mode_combo = QComboBox()
        self.mode_combo.addItems(["strict", "balanced", "conservative"])
        self.mode_combo.setCurrentText(self.config.policy_mode)
        self.mode_combo.currentTextChanged.connect(self._on_mode_changed)
        mode_layout.addWidget(self.mode_combo)
        settings_layout.addLayout(mode_layout)

        # OCR toggle
        self.ocr_check = QCheckBox("Enable OCR (for scanned pages)")
        self.ocr_check.setChecked(self.config.ocr.enabled)
        self.ocr_check.toggled.connect(self._on_ocr_toggled)
        settings_layout.addWidget(self.ocr_check)

        # NER toggle
        self.ner_check = QCheckBox("Enable NER (spaCy)")
        self.ner_check.setChecked(self.config.detection.ner_enabled)
        self.ner_check.toggled.connect(self._on_ner_toggled)
        settings_layout.addWidget(self.ner_check)

        # LLM toggle
        self.llm_check = QCheckBox("Enable LLM fallback")
        self.llm_check.setChecked(self.config.detection.llm_enabled)
        self.llm_check.toggled.connect(self._on_llm_toggled)
        settings_layout.addWidget(self.llm_check)

        left_layout.addWidget(settings_group)

        # Action buttons
        actions_group = QGroupBox("Actions")
        actions_layout = QVBoxLayout(actions_group)

        self.btn_analyze = QPushButton("Analyze")
        self.btn_analyze.setMinimumHeight(40)
        self.btn_analyze.setStyleSheet(
            "QPushButton { background-color: #1565c0; color: white; "
            "font-weight: bold; border-radius: 4px; }"
            "QPushButton:hover { background-color: #1976d2; }"
            "QPushButton:disabled { background-color: #90a4ae; }"
        )
        self.btn_analyze.clicked.connect(self._run_analyze)
        actions_layout.addWidget(self.btn_analyze)

        self.btn_redact = QPushButton("Anonymize")
        self.btn_redact.setMinimumHeight(40)
        self.btn_redact.setEnabled(False)
        self.btn_redact.setStyleSheet(
            "QPushButton { background-color: #c62828; color: white; "
            "font-weight: bold; border-radius: 4px; }"
            "QPushButton:hover { background-color: #e53935; }"
            "QPushButton:disabled { background-color: #90a4ae; }"
        )
        self.btn_redact.clicked.connect(self._run_redact)
        actions_layout.addWidget(self.btn_redact)

        self.btn_open_output = QPushButton("Open Output Folder")
        self.btn_open_output.setEnabled(False)
        self.btn_open_output.clicked.connect(self._open_output)
        actions_layout.addWidget(self.btn_open_output)

        left_layout.addWidget(actions_group)

        # Progress
        self.progress_bar = QProgressBar()
        self.progress_bar.setVisible(False)
        left_layout.addWidget(self.progress_bar)

        self.progress_label = QLabel("")
        left_layout.addWidget(self.progress_label)

        left_layout.addStretch()

        # Right panel: results tabs
        right_panel = QTabWidget()

        # Entities tab
        self.entity_table = QTableWidget()
        self.entity_table.setColumnCount(7)
        self.entity_table.setHorizontalHeaderLabels([
            "Enabled", "Page", "Type", "Text", "Confidence", "Source", "Action"
        ])
        header = self.entity_table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(4, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(5, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(6, QHeaderView.ResizeMode.ResizeToContents)
        self.entity_table.setAlternatingRowColors(True)
        right_panel.addTab(self.entity_table, "Entities")

        # Log tab
        self.log_text = QTextEdit()
        self.log_text.setReadOnly(True)
        self.log_text.setFont(QFont("Consolas", 9))
        right_panel.addTab(self.log_text, "Log")

        # Summary tab
        self.summary_text = QTextEdit()
        self.summary_text.setReadOnly(True)
        right_panel.addTab(self.summary_text, "Summary")

        # Splitter
        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.addWidget(left_panel)
        splitter.addWidget(right_panel)
        splitter.setSizes([300, 700])
        main_layout.addWidget(splitter)

        # File tracking
        self._loaded_files: list[str] = []

    def _setup_menu(self) -> None:
        """Setup menu bar."""
        menubar = self.menuBar()

        file_menu = menubar.addMenu("File")

        open_action = QAction("Open PDF(s)...", self)
        open_action.setShortcut("Ctrl+O")
        open_action.triggered.connect(self._select_files)
        file_menu.addAction(open_action)

        file_menu.addSeparator()

        exit_action = QAction("Exit", self)
        exit_action.setShortcut("Ctrl+Q")
        exit_action.triggered.connect(self.close)
        file_menu.addAction(exit_action)

        help_menu = menubar.addMenu("Help")
        about_action = QAction("About", self)
        about_action.triggered.connect(self._show_about)
        help_menu.addAction(about_action)

    def _setup_statusbar(self) -> None:
        """Setup status bar."""
        self.statusBar().showMessage("Ready")

    # === Drag & Drop ===

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        if event.mimeData().hasUrls():
            urls = event.mimeData().urls()
            if any(u.toLocalFile().lower().endswith(".pdf") for u in urls):
                event.acceptProposedAction()

    def dropEvent(self, event: QDropEvent) -> None:
        files = [
            u.toLocalFile()
            for u in event.mimeData().urls()
            if u.toLocalFile().lower().endswith(".pdf")
        ]
        if files:
            self._add_files(files)

    # === File Management ===

    def _select_files(self) -> None:
        files, _ = QFileDialog.getOpenFileNames(
            self, "Select PDF Files", "", "PDF Files (*.pdf)"
        )
        if files:
            self._add_files(files)

    def _add_files(self, files: list[str]) -> None:
        for f in files:
            if f not in self._loaded_files:
                self._loaded_files.append(f)

        self.file_list.setPlainText("\n".join(
            Path(f).name for f in self._loaded_files
        ))
        self.btn_analyze.setEnabled(bool(self._loaded_files))
        self.statusBar().showMessage(f"{len(self._loaded_files)} file(s) loaded")
        self._log(f"Added {len(files)} file(s)")

    def _clear_files(self) -> None:
        self._loaded_files.clear()
        self.file_list.clear()
        self.entity_table.setRowCount(0)
        self.summary_text.clear()
        self.btn_analyze.setEnabled(False)
        self.btn_redact.setEnabled(False)
        self.btn_open_output.setEnabled(False)
        self.current_result = None
        self.statusBar().showMessage("Ready")

    # === Settings ===

    def _on_mode_changed(self, mode: str) -> None:
        self.config.policy_mode = mode
        self.pipeline = AnonymizationPipeline(self.config)
        self._log(f"Policy mode: {mode}")

    def _on_ocr_toggled(self, checked: bool) -> None:
        self.config.ocr.enabled = checked
        self.pipeline = AnonymizationPipeline(self.config)

    def _on_ner_toggled(self, checked: bool) -> None:
        self.config.detection.ner_enabled = checked
        self.pipeline = AnonymizationPipeline(self.config)

    def _on_llm_toggled(self, checked: bool) -> None:
        self.config.detection.llm_enabled = checked
        self.pipeline = AnonymizationPipeline(self.config)

    # === Pipeline Execution ===

    def _run_analyze(self) -> None:
        if not self._loaded_files:
            return
        self._start_worker(analyze_only=True)

    def _run_redact(self) -> None:
        if not self._loaded_files:
            return

        # Update entity enabled states from table
        if self.current_result and self.current_result.entities:
            for row in range(self.entity_table.rowCount()):
                cb_widget = self.entity_table.cellWidget(row, 0)
                if cb_widget and row < len(self.current_result.entities):
                    cb = cb_widget.findChild(QCheckBox)
                    if cb:
                        self.current_result.entities[row].user_enabled = cb.isChecked()

        self._start_worker(analyze_only=False)

    def _start_worker(self, analyze_only: bool) -> None:
        """Start background processing."""
        self.btn_analyze.setEnabled(False)
        self.btn_redact.setEnabled(False)
        self.progress_bar.setVisible(True)
        self.progress_bar.setValue(0)

        self.worker = WorkerThread(
            pipeline=self.pipeline,
            files=self._loaded_files,
            analyze_only=analyze_only,
        )
        self.worker.progress.connect(self._on_worker_progress)
        self.worker.finished.connect(self._on_worker_finished)
        self.worker.error.connect(self._on_worker_error)
        self.worker.log_message.connect(self._log)
        self.worker.start()

    def _on_worker_progress(self, stage: str, pct: float) -> None:
        self.progress_bar.setValue(int(pct * 100))
        self.progress_label.setText(stage)

    def _on_worker_finished(self, result: Any) -> None:
        self.progress_bar.setVisible(False)
        self.progress_label.setText("")
        self.btn_analyze.setEnabled(True)

        if isinstance(result, list):
            # Batch results
            self._show_batch_results(result)
        elif isinstance(result, PipelineResult):
            self.current_result = result
            self._show_result(result)

    def _on_worker_error(self, error_msg: str) -> None:
        self.progress_bar.setVisible(False)
        self.progress_label.setText("")
        self.btn_analyze.setEnabled(True)
        self._log(f"ERROR: {error_msg}")
        QMessageBox.critical(self, "Error", f"Processing failed:\n{error_msg}")

    # === Results Display ===

    def _show_result(self, result: PipelineResult) -> None:
        """Display results in the UI."""
        if not result.success:
            self._log(f"FAILED: {result.error}")
            QMessageBox.warning(
                self, "Processing Error",
                f"Processing failed:\n{result.error}"
            )
            return

        # Populate entity table
        self.entity_table.setRowCount(0)
        for entity in result.entities:
            row = self.entity_table.rowCount()
            self.entity_table.insertRow(row)

            # Checkbox
            cb = QCheckBox()
            cb.setChecked(entity.user_enabled)
            cb_container = QWidget()
            cb_layout = QHBoxLayout(cb_container)
            cb_layout.addWidget(cb)
            cb_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
            cb_layout.setContentsMargins(0, 0, 0, 0)
            self.entity_table.setCellWidget(row, 0, cb_container)

            self.entity_table.setItem(row, 1, QTableWidgetItem(str(entity.page_number + 1)))
            self.entity_table.setItem(row, 2, QTableWidgetItem(entity.entity_type.value))

            text_display = entity.text if len(entity.text) <= 50 else entity.text[:47] + "..."
            self.entity_table.setItem(row, 3, QTableWidgetItem(text_display))
            self.entity_table.setItem(row, 4, QTableWidgetItem(f"{entity.confidence:.0%}"))
            self.entity_table.setItem(row, 5, QTableWidgetItem(entity.source.value))
            self.entity_table.setItem(row, 6, QTableWidgetItem(entity.action.value))

        # Summary
        summary_lines = [
            f"Document: {Path(result.input_path).name}",
            f"Type: {result.document_type}",
            f"Entities detected: {result.entities_detected}",
            f"Entities to redact: {result.entities_redacted}",
            f"Entity groups: {result.entity_groups}",
        ]
        if result.output_path:
            summary_lines.append(f"Output: {result.output_path}")
            summary_lines.append(
                f"Verification: {'PASSED' if result.verification_passed else 'FAILED'}"
            )
            if result.verification_issues:
                summary_lines.append(f"Verification issues: {result.verification_issues}")

        if result.warnings:
            summary_lines.append("\nWarnings:")
            for w in result.warnings:
                summary_lines.append(f"  - {w}")

        self.summary_text.setPlainText("\n".join(summary_lines))

        # Enable redaction button if analysis was successful
        self.btn_redact.setEnabled(True)

        if result.output_path:
            self.btn_open_output.setEnabled(True)
            self.statusBar().showMessage(
                f"Redaction complete: {result.entities_redacted} entities redacted"
            )
        else:
            self.statusBar().showMessage(
                f"Analysis complete: {result.entities_detected} entities found"
            )

        self._log(f"Found {result.entities_detected} entities")
        if result.output_path:
            self._log(f"Output saved to: {result.output_path}")

    def _show_batch_results(self, results: list[PipelineResult]) -> None:
        """Display batch processing results."""
        success = sum(1 for r in results if r.success)
        failed = len(results) - success

        summary_lines = [
            f"Batch processing complete",
            f"Total files: {len(results)}",
            f"Successful: {success}",
            f"Failed: {failed}",
            "",
        ]

        for r in results:
            name = Path(r.input_path).name
            if r.success:
                summary_lines.append(
                    f"  {name}: {r.entities_redacted} redacted, "
                    f"verification {'PASSED' if r.verification_passed else 'FAILED'}"
                )
            else:
                summary_lines.append(f"  {name}: FAILED - {r.error}")

        self.summary_text.setPlainText("\n".join(summary_lines))

        if results and results[0].output_path:
            self.btn_open_output.setEnabled(True)
            self.current_result = results[0]

        self.statusBar().showMessage(
            f"Batch complete: {success} OK, {failed} failed"
        )

    # === Utilities ===

    def _log(self, message: str) -> None:
        """Add message to log panel."""
        self.log_text.append(message)

    def _open_output(self) -> None:
        """Open the output directory in file explorer."""
        if self.current_result and self.current_result.output_path:
            output_dir = str(Path(self.current_result.output_path).parent)
            if sys.platform == "win32":
                os.startfile(output_dir)
            elif sys.platform == "darwin":
                subprocess.run(["open", output_dir])
            else:
                subprocess.run(["xdg-open", output_dir])

    def _show_about(self) -> None:
        QMessageBox.about(
            self,
            "About PDF Anonymizer",
            "PDF Sensitive Data Anonymizer v1.0.0\n\n"
            "Enterprise-grade PDF redaction tool with\n"
            "Italian language support.\n\n"
            "Features:\n"
            "- Pattern-based detection with checksum validation\n"
            "- NER with spaCy Italian model\n"
            "- Irreversible PDF redaction\n"
            "- Post-redaction verification\n"
            "- Audit reporting",
        )


def run_gui(config: AppConfig) -> None:
    """Launch the GUI application."""
    app = QApplication.instance()
    if app is None:
        app = QApplication(sys.argv)

    app.setApplicationName("PDF Anonymizer")
    app.setStyle("Fusion")

    # Apply a clean stylesheet
    app.setStyleSheet("""
        QMainWindow { background-color: #fafafa; }
        QGroupBox {
            font-weight: bold;
            border: 1px solid #e0e0e0;
            border-radius: 6px;
            margin-top: 10px;
            padding-top: 15px;
        }
        QGroupBox::title {
            subcontrol-origin: margin;
            left: 10px;
            padding: 0 5px;
        }
        QTableWidget {
            border: 1px solid #e0e0e0;
            gridline-color: #f0f0f0;
            alternate-background-color: #f5f5f5;
        }
        QHeaderView::section {
            background-color: #1a237e;
            color: white;
            padding: 6px;
            border: none;
            font-weight: bold;
        }
        QProgressBar {
            border: 1px solid #bbb;
            border-radius: 4px;
            text-align: center;
        }
        QProgressBar::chunk {
            background-color: #1565c0;
            border-radius: 3px;
        }
        QTextEdit {
            border: 1px solid #e0e0e0;
            border-radius: 4px;
        }
        QComboBox {
            padding: 4px;
            border: 1px solid #ccc;
            border-radius: 4px;
        }
    """)

    window = MainWindow(config)
    window.show()

    sys.exit(app.exec())
