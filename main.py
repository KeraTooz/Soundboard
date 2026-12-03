import json
import shutil
import sys
from pathlib import Path

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtGui import QFont, QAction
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QFrame, QLabel, QPushButton,
    QFileDialog, QVBoxLayout, QHBoxLayout, QGridLayout, QScrollArea,
    QSlider, QComboBox, QMessageBox, QSizePolicy, QMenu
)
from PySide6.QtMultimedia import QMediaPlayer, QAudioOutput, QMediaDevices, QMediaFormat


APP_NAME = "Sound"
AUDIO_EXTENSIONS = {".mp3", ".wav", ".ogg", ".flac", ".m4a", ".aac", ".wma"}
APP_DIR = Path.home() / "AppData" / "Local" / "Sound"
MUSIC_DIR = APP_DIR / "Sounds"
DATA_FILE = APP_DIR / "library.json"

STYLE = """
QMainWindow, QWidget#root { background: #101014; color: #F4F2F8; }
QWidget { color: #F4F2F8; font-family: 'Segoe UI'; font-size: 10pt; }
QFrame#sidebar { background: #17171E; border-right: 1px solid #292832; }
QFrame#playerbar { background: #191820; border-top: 1px solid #302D39; }
QLabel#brand { font-size: 17pt; font-weight: 800; letter-spacing: 2px; }
QLabel#muted { color: #9693A2; }
QLabel#section { font-size: 19pt; font-weight: 700; }
QPushButton {
  background: #24232D; border: 1px solid #34313F; border-radius: 10px;
  padding: 9px 13px; color: #F4F2F8;
}
QPushButton:hover { background: #302B3D; border-color: #8B5CF6; }
QPushButton:pressed { background: #43345F; }
QPushButton#primary { background: #8B5CF6; border: 0; color: white; font-weight: 700; }
QPushButton#primary:hover { background: #9B73F8; }
QPushButton#icon { min-width: 36px; max-width: 36px; min-height: 34px; max-height: 34px; padding: 0; font-size: 14pt; }
QFrame#soundcard { background: #1B1A23; border: 1px solid #302D39; border-radius: 14px; }
QFrame#soundcard:hover { border: 1px solid #8B5CF6; }
QSlider::groove:horizontal { height: 5px; background: #393644; border-radius: 2px; }
QSlider::sub-page:horizontal { background: #A78BFA; border-radius: 2px; }
QSlider::handle:horizontal { background: #FFFFFF; width: 12px; margin: -4px 0; border-radius: 6px; }
QComboBox { background: #24232D; border: 1px solid #393644; border-radius: 8px; padding: 7px; }
QComboBox QAbstractItemView { background: #24232D; selection-background-color: #6241A5; }
QScrollArea { border: 0; background: transparent; }
QMenu { background: #24232D; border: 1px solid #393644; }
QMenu::item:selected { background: #6241A5; }
"""


def app_paths():
    APP_DIR.mkdir(parents=True, exist_ok=True)
    MUSIC_DIR.mkdir(parents=True, exist_ok=True)


def format_time(ms):
    seconds = max(0, int(ms // 1000))
    return f"{seconds // 60}:{seconds % 60:02d}"


class SoundCard(QFrame):
    def __init__(self, item, play_callback, delete_callback):
        super().__init__()
        self.setObjectName("soundcard")
        self.setFrameShape(QFrame.Shape.StyledPanel)
        self.setMinimumHeight(142)
        self.item = item
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(9)

        top = QHBoxLayout()
        glyph = QLabel("♫")
        glyph.setStyleSheet("font-size: 25pt; color: #B69AFB;")
        top.addWidget(glyph)
        top.addStretch()
        more = QPushButton("···")
        more.setObjectName("icon")
        more.setToolTip("Hapus audio")
        more.clicked.connect(lambda: delete_callback(item))
        top.addWidget(more)
        layout.addLayout(top)

        title = QLabel(item["name"])
        title.setStyleSheet("font-weight: 700; font-size: 11pt;")
        title.setWordWrap(True)
        layout.addWidget(title)
        sub = QLabel(item.get("filename", "Audio"))
        sub.setObjectName("muted")
        sub.setWordWrap(True)
        layout.addWidget(sub)

        bottom = QHBoxLayout()
        bottom.addWidget(QLabel("AUDIO"))
        bottom.addStretch()
        play = QPushButton("▶  Play")
        play.setObjectName("primary")
        play.clicked.connect(lambda: play_callback(item))
        bottom.addWidget(play)
        layout.addLayout(bottom)


class SoundWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        app_paths()
        self.setWindowTitle("Sound — Soundboard")
        self.resize(1060, 700)
        self.setMinimumSize(760, 540)

        self.player = QMediaPlayer(self)
        self.audio_output = QAudioOutput(self)
        self.player.setAudioOutput(self.audio_output)
        self.player.positionChanged.connect(self.update_position)
        self.player.durationChanged.connect(self.update_duration)
        self.player.mediaStatusChanged.connect(self.media_status_changed)
        self.player.playbackStateChanged.connect(self.update_play_button)

        self.items = self.load_library()
        self.current_item = None
        self.repeat_one = False
        self.duration = 0
        self.sidebar_visible = True

        root = QWidget()
        root.setObjectName("root")
        self.setCentralWidget(root)
        outer = QVBoxLayout(root)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        main_row = QHBoxLayout()
        main_row.setContentsMargins(0, 0, 0, 0)
        main_row.setSpacing(0)
        outer.addLayout(main_row, 1)

        self.sidebar = QFrame()
        self.sidebar.setObjectName("sidebar")
        self.sidebar.setFixedWidth(205)
        side = QVBoxLayout(self.sidebar)
        side.setContentsMargins(17, 22, 17, 18)
        side.setSpacing(13)

        brand = QLabel("♫  SOUND")
        brand.setObjectName("brand")
        side.addWidget(brand)
        tagline = QLabel("YOUR PERSONAL SOUNDBOARD")
        tagline.setObjectName("muted")
        tagline.setStyleSheet("font-size: 7pt; letter-spacing: 1px;")
        side.addWidget(tagline)
        side.addSpacing(18)

        self.upload_btn = QPushButton("＋   Upload audio")
        self.upload_btn.setObjectName("primary")
        self.upload_btn.clicked.connect(self.upload_audio)
        side.addWidget(self.upload_btn)

        library_btn = QPushButton("▦   My Sounds")
        library_btn.setStyleSheet("text-align: left;")
        library_btn.clicked.connect(lambda: self.scroll.verticalScrollBar().setValue(0))
        side.addWidget(library_btn)

        side.addStretch()
        side.addWidget(QLabel("AUDIO OUTPUT"))
        self.output_combo = QComboBox()
        self.output_combo.setMinimumWidth(160)
        self.output_combo.currentIndexChanged.connect(self.change_output)
        side.addWidget(self.output_combo)
        self.refresh_output_devices()
        hint = QLabel("Pilih perangkat virtual cable agar suara masuk ke input mic game.")
        hint.setObjectName("muted")
        hint.setWordWrap(True)
        hint.setStyleSheet("font-size: 8pt;")
        side.addWidget(hint)

        cable_status_title = QLabel("VIRTUAL CABLE")
        side.addWidget(cable_status_title)
        self.cable_status = QLabel("Checking audio devices...")
        self.cable_status.setObjectName("muted")
        self.cable_status.setWordWrap(True)
        self.cable_status.setStyleSheet("font-size: 8pt;")
        side.addWidget(self.cable_status)

        cable_setup_btn = QPushButton("Install / Help")
        cable_setup_btn.clicked.connect(self.open_cable_setup)
        side.addWidget(cable_setup_btn)

        main_row.addWidget(self.sidebar)

        content = QWidget()
        content_layout = QVBoxLayout(content)
        content_layout.setContentsMargins(25, 22, 25, 18)
        content_layout.setSpacing(14)

        header = QHBoxLayout()
        self.sidebar_toggle = QPushButton("☰")
        self.sidebar_toggle.setObjectName("icon")
        self.sidebar_toggle.clicked.connect(self.toggle_sidebar)
        header.addWidget(self.sidebar_toggle)
        header.addSpacing(8)
        heading_col = QVBoxLayout()
        heading = QLabel("My Sounds")
        heading.setObjectName("section")
        heading_col.addWidget(heading)
        self.count_label = QLabel("Your uploaded audio collection")
        self.count_label.setObjectName("muted")
        heading_col.addWidget(self.count_label)
        header.addLayout(heading_col)
        header.addStretch()
        self.upload_btn_header = QPushButton("＋  Add audio")
        header.addWidget(self.upload_btn_header)
        self.upload_btn_header.setObjectName("primary")
        self.upload_btn_header.clicked.connect(self.upload_audio)
        content_layout.addLayout(header)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.grid_host = QWidget()
        self.grid = QGridLayout(self.grid_host)
        self.grid.setContentsMargins(2, 4, 2, 8)
        self.grid.setSpacing(14)
        self.scroll.setWidget(self.grid_host)
        content_layout.addWidget(self.scroll, 1)
        main_row.addWidget(content, 1)

        self.playerbar = QFrame()
        self.playerbar.setObjectName("playerbar")
        bar = QVBoxLayout(self.playerbar)
        bar.setContentsMargins(22, 12, 22, 13)
        bar.setSpacing(8)

        topbar = QHBoxLayout()
        self.cover = QLabel("♫")
        self.cover.setStyleSheet("font-size: 22pt; color: #B69AFB;")
        self.cover.setFixedWidth(42)
        topbar.addWidget(self.cover)
        track_col = QVBoxLayout()
        self.track_title = QLabel("No audio selected")
        self.track_title.setStyleSheet("font-weight: 700;")
        self.track_subtitle = QLabel("Choose a sound from your library")
        self.track_subtitle.setObjectName("muted")
        track_col.addWidget(self.track_title)
        track_col.addWidget(self.track_subtitle)
        topbar.addLayout(track_col)
        topbar.addStretch()

        self.repeat_btn = QPushButton("↻")
        self.repeat_btn.setObjectName("icon")
        self.repeat_btn.setToolTip("Repeat one")
        self.repeat_btn.setCheckable(True)
        self.repeat_btn.clicked.connect(self.toggle_repeat)
        topbar.addWidget(self.repeat_btn)
        self.play_btn = QPushButton("▶")
        self.play_btn.setObjectName("primary")
        self.play_btn.setFixedSize(46, 42)
        self.play_btn.clicked.connect(self.toggle_play_pause)
        topbar.addWidget(self.play_btn)
        bar.addLayout(topbar)

        seekrow = QHBoxLayout()
        self.current_time = QLabel("0:00")
        self.current_time.setObjectName("muted")
        self.seek = QSlider(Qt.Orientation.Horizontal)
        self.seek.setRange(0, 0)
        self.seek.sliderMoved.connect(self.player.setPosition)
        self.total_time = QLabel("0:00")
        self.total_time.setObjectName("muted")
        seekrow.addWidget(self.current_time)
        seekrow.addWidget(self.seek, 1)
        seekrow.addWidget(self.total_time)
        bar.addLayout(seekrow)
        outer.addWidget(self.playerbar)

        self.setStyleSheet(STYLE)
        self.render_cards()

    def load_library(self):
        if DATA_FILE.exists():
            try:
                data = json.loads(DATA_FILE.read_text(encoding="utf-8"))
                return [x for x in data if Path(x.get("path", "")).exists()]
            except (OSError, ValueError, TypeError):
                return []
        return []

    def save_library(self):
        DATA_FILE.write_text(json.dumps(self.items, ensure_ascii=False, indent=2), encoding="utf-8")

    def render_cards(self):
        while self.grid.count():
            child = self.grid.takeAt(0)
            if child.widget():
                child.widget().deleteLater()
        self.count_label.setText(f"{len(self.items)} audio file(s) in your collection")
        if not self.items:
            empty = QLabel("Belum ada audio.\nKlik  Upload audio  untuk menambahkan lagu atau sound effect.")
            empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
            empty.setObjectName("muted")
            empty.setMinimumHeight(230)
            self.grid.addWidget(empty, 0, 0, 1, 3)
            return
        for index, item in enumerate(self.items):
            card = SoundCard(item, self.play_item, self.delete_item)
            self.grid.addWidget(card, index // 3, index % 3)

    def upload_audio(self):
        files, _ = QFileDialog.getOpenFileNames(
            self, "Pilih audio", str(Path.home()),
            "Audio files (*.mp3 *.wav *.ogg *.flac *.m4a *.aac *.wma)"
        )
        if not files:
            return
        added = 0
        for file_name in files:
            source = Path(file_name)
            if source.suffix.lower() not in AUDIO_EXTENSIONS:
                continue
            destination = MUSIC_DIR / source.name
            if destination.exists():
                destination = MUSIC_DIR / f"{source.stem}_{len(self.items)+1}{source.suffix}"
            try:
                shutil.copy2(source, destination)
                self.items.append({
                    "name": source.stem,
                    "filename": source.name,
                    "path": str(destination)
                })
                added += 1
            except OSError as error:
                QMessageBox.warning(self, "Upload gagal", str(error))
        self.save_library()
        self.render_cards()
        if added:
            self.track_subtitle.setText(f"{added} audio added to library")

    def play_item(self, item):
        self.current_item = item
        self.track_title.setText(item["name"])
        self.track_subtitle.setText("Now playing • Soundboard")
        self.player.setSource(QUrl.fromLocalFile(item["path"]))
        self.player.play()

    def delete_item(self, item):
        answer = QMessageBox.question(self, "Hapus audio", f"Hapus '{item['name']}' dari library?")
        if answer != QMessageBox.StandardButton.Yes:
            return
        if self.current_item == item:
            self.player.stop()
            self.current_item = None
            self.track_title.setText("No audio selected")
            self.track_subtitle.setText("Choose a sound from your library")
        try:
            Path(item["path"]).unlink(missing_ok=True)
        except OSError:
            pass
        self.items = [x for x in self.items if x != item]
        self.save_library()
        self.render_cards()

    def toggle_play_pause(self):
        if self.current_item is None:
            if self.items:
                self.play_item(self.items[0])
            return
        if self.player.playbackState() == QMediaPlayer.PlaybackState.PlayingState:
            self.player.pause()
        else:
            self.player.play()

    def update_play_button(self, state):
        self.play_btn.setText("Ⅱ" if state == QMediaPlayer.PlaybackState.PlayingState else "▶")

    def toggle_repeat(self, checked):
        self.repeat_one = checked
        self.repeat_btn.setStyleSheet(
            "background: #6241A5; color: white;" if checked else ""
        )

    def media_status_changed(self, status):
        if status == QMediaPlayer.MediaStatus.EndOfMedia and self.repeat_one:
            self.player.setPosition(0)
            self.player.play()

    def update_position(self, position):
        if not self.seek.isSliderDown():
            self.seek.setValue(position)
        self.current_time.setText(format_time(position))

    def update_duration(self, duration):
        self.duration = duration
        self.seek.setRange(0, duration)
        self.total_time.setText(format_time(duration))

    def refresh_output_devices(self):
        self.output_combo.blockSignals(True)
        self.output_combo.clear()
        devices = QMediaDevices.audioOutputs()
        default = QMediaDevices.defaultAudioOutput()
        default_index = 0
        for index, device in enumerate(devices):
            self.output_combo.addItem(device.description(), device)
            if device.id() == default.id():
                default_index = index
        if devices:
            self.output_combo.setCurrentIndex(default_index)
            self.audio_output.setDevice(devices[default_index])
        else:
            self.output_combo.addItem("No audio output device")
        self.output_combo.blockSignals(False)
        self.update_cable_status()

    def update_cable_status(self):
        names = [device.description().lower() for device in QMediaDevices.audioOutputs()]
        has_cable = any("cable input" in name and "vb-audio" in name for name in names)
        if has_cable:
            self.cable_status.setText("VB-CABLE detected. Select CABLE Input above.")
            self.cable_status.setStyleSheet("font-size: 8pt; color: #86EFAC;")
        else:
            self.cable_status.setText("Not detected. Install the official driver, then restart Windows.")
            self.cable_status.setStyleSheet("font-size: 8pt; color: #FBBF24;")

    def open_cable_setup(self):
        QMessageBox.information(
            self,
            "Virtual cable setup",
            "Sound.exe cannot create a Windows virtual microphone by itself. "
            "Windows requires a separately installed, digitally signed audio driver.\\n\\n"
            "This button opens the official VB-Audio download page. Download VB-CABLE "
            "only from that website, extract it, run the matching installer as Administrator, "
            "and restart Windows if requested.\\n\\n"
            "After installation, select 'CABLE Input' as Sound.exe's output and "
            "'CABLE Output' as the microphone input in Roblox (if available)."
        )
        QDesktopServices.openUrl(QUrl("https://vb-audio.com/Cable/"))

    def change_output(self, index):
        device = self.output_combo.itemData(index)
        if device is not None:
            self.audio_output.setDevice(device)

    def toggle_sidebar(self):
        self.sidebar_visible = not self.sidebar_visible
        self.sidebar.setVisible(self.sidebar_visible)

    def closeEvent(self, event):
        self.player.stop()
        super().closeEvent(event)


def main():
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setFont(QFont("Segoe UI", 10))
    window = SoundWindow()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
