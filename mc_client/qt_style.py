"""Qt Widgets stylesheet for the server workspace."""

STYLE = """
QMainWindow, QWidget#workspace, QDialog, QMenu { background: #0e1524; }
QWidget { color: #e5edf7; font: 13px "Segoe UI"; }
QWidget#header, QWidget#consoleHeader, QWidget#editorToolbar { background: #0e1524; }
QWidget#sidebar { background: #0c1320; border-right: 1px solid #202e42; }
QWidget#consoleHeader, QWidget#consoleForm, QWidget#editorToolbar { border-bottom: 1px solid #202e42; }
QWidget#statusBar, QPlainTextEdit#log, QWidget#consoleForm { background: #0b111d; }
QWidget#editorPanel, QTextEdit#editor {
    background: qlineargradient(x1:0, y1:0, x2:0.72, y2:1, stop:0 #142139,
        stop:0.48 #101a2d, stop:1 #141f33);
}
QLabel[muted="true"] { color: #a4b7cf; }
QLabel#title, QLabel#treeTitle, QLabel#consoleTitle { font-weight: 600; }
QLabel#conflict { color: #f3bc61; }
QWidget#conflictBar { background: #182437; }
QWidget#statusBar QLabel { font-size: 11px; }
QPlainTextEdit, QTextEdit { border: 0; selection-background-color: #294361; font: 14px "Consolas"; }
QDialog QPlainTextEdit { background: #101827; border: 1px solid #202e42; color: #e5edf7; }
QDialog QListWidget, QDialog QScrollArea, QDialog QScrollArea QWidget {
    background: #101827; border: 0;
}
QDialog QListWidget::item { padding: 5px 8px; }
QDialog QListWidget::item:selected { background: #28415c; }
QDialog QScrollArea QPushButton { background: #182437; border: 1px solid #202e42; }
QDialog QScrollArea QPushButton:hover { background: #233750; }
QPlainTextEdit#log { font: 12px "Consolas"; color: #a4b7cf; }
QTreeWidget { background: #0c1320; border: 0; outline: 0; color: #a4b7cf; }
QTreeWidget::item { height: 32px; border-radius: 5px; }
QTreeWidget::item:selected { background: #1b293c; color: #e5edf7; }
QLineEdit { background: #0b111d; border: 1px solid #202e42; border-radius: 4px; padding: 5px 8px; }
QLineEdit:focus { border-color: #4a7896; }
QTextEdit#commandLine { background: #0b111d; border: 1px solid #202e42;
    border-radius: 4px; padding: 6px 8px; }
QTextEdit#commandLine:focus { border-color: #4a7896; }
QPushButton, QToolButton { background: #182437; border: 1px solid #202e42; border-radius: 5px; padding: 5px 10px; }
QPushButton:hover, QToolButton:hover { background: #233750; }
QPushButton:disabled { color: #a4b7cf; }
QPushButton#send { background: #6ccaff; color: #081522; border: 0; font-weight: 600; }
QPushButton#send:hover { background: #97daff; }
QPushButton#send:disabled { background: #182437; color: #829ab7; }
QPushButton[flat="true"], QToolButton[flat="true"] { background: transparent; border: 0; color: #a4b7cf; }
QPushButton[flat="true"]:hover, QToolButton[flat="true"]:hover { background: #182437; }
QTabBar::tab { background: #0d1423; color: #a4b7cf; border: 0; border-top: 2px solid #0d1423;
    border-bottom: 1px solid #202e42; min-width: 155px; padding: 10px 12px; }
QTabBar::tab:selected { background: #142139; color: #e5edf7; border-top-color: #55e5ca; }
QTabBar::base { border: 0; background: #202e42; }
QPushButton#closeTab { padding: 0 2px; min-width: 14px; }
QTabWidget::pane { border: 0; }
QMenu::item { padding: 6px 24px; }
QMenu::item:selected { background: #233750; }
QSplitter::handle { background: #202e42; }
"""
