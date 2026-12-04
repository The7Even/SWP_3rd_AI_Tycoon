import os
import math
import random
from PyQt6.QtWidgets import (
    QMainWindow, QWidget, QHBoxLayout, QVBoxLayout, QGridLayout,
    QLabel, QFrame, QPushButton, QMessageBox, QFileDialog, QDialog, QLineEdit
)
from PyQt6.QtCore import Qt, QTimer, QPropertyAnimation, QParallelAnimationGroup, QPoint, QEasingCurve
from PyQt6.QtGui import QFontMetrics, QPainter, QColor
from core.game_state import GameState
from core.save_manager import SaveManager
from core.sound_manager import SoundManager
from core.number_format import format_number, format_rate
from core.resource_path import get_app_dir
from ui.console_widget import VirtualConsoleWidget
from ui.tree_widget import UpgradeTreeWidget
from ui.news_dialog import NewsDialog
from ui.window_style import apply_dark_titlebar


class SingularityOverlayWidget(QWidget):
    """v8.0 2^1024 붕괴 암전(클릭 차단) 및 ENDING S 격벽 파쇄 섬광(플래시) 전용 풀스크린 오버레이"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._mode = "hidden"
        self._flash_color = QColor("#ffffff")
        self._flash_alpha = 0
        self._flash_step_alpha = 20

        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, False)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(40, 40, 40, 40)
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.lbl_main = QLabel("")
        self.lbl_main.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_main.setStyleSheet("""
            background-color: transparent;
            color: #f85149;
            font-family: 'Consolas', 'D2Coding', monospace;
            font-size: 16px;
            font-weight: bold;
            letter-spacing: 1px;
            border: none;
        """)

        self.lbl_sub = QLabel("")
        self.lbl_sub.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_sub.setStyleSheet("""
            background-color: transparent;
            color: #8b949e;
            font-family: 'Consolas', 'D2Coding', monospace;
            font-size: 12px;
            letter-spacing: 0.5px;
            border: none;
        """)

        layout.addWidget(self.lbl_main)
        layout.addWidget(self.lbl_sub)

        self.flash_timer = QTimer(self)
        self.flash_timer.timeout.connect(self._step_flash)
        self.hide()

    def show_blackout(self, main_text: str, sub_text: str = ""):
        self.flash_timer.stop()
        self._mode = "blackout"
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, False)
        self.lbl_main.setText(main_text)
        self.lbl_sub.setText(sub_text)
        self.lbl_main.show()
        self.lbl_sub.setVisible(bool(sub_text))
        if self.parentWidget():
            self.setGeometry(self.parentWidget().rect())
        self.show()
        self.raise_()
        self.update()

    def trigger_flash(self, hex_color: str = "#ffffff", duration_ms: int = 360):
        self.flash_timer.stop()
        self._mode = "flash"
        self._flash_color = QColor(hex_color)
        self._flash_alpha = 215
        ticks = max(4, duration_ms // 25)
        self._flash_step_alpha = max(8, int(self._flash_alpha / ticks))
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.lbl_main.hide()
        self.lbl_sub.hide()
        if self.parentWidget():
            self.setGeometry(self.parentWidget().rect())
        self.show()
        self.raise_()
        self.update()
        self.flash_timer.start(25)

    def _step_flash(self):
        self._flash_alpha -= self._flash_step_alpha
        if self._flash_alpha <= 0:
            self.clear_overlay()
        else:
            self.update()

    def clear_overlay(self):
        self.flash_timer.stop()
        self._mode = "hidden"
        self._flash_alpha = 0
        self.hide()

    def paintEvent(self, event):
        painter = QPainter(self)
        if self._mode == "blackout":
            painter.fillRect(self.rect(), QColor(3, 4, 6, 255))
        elif self._mode == "flash" and self._flash_alpha > 0:
            c = QColor(self._flash_color)
            c.setAlpha(max(0, min(255, self._flash_alpha)))
            painter.fillRect(self.rect(), c)

    def mousePressEvent(self, event):
        if self._mode == "blackout":
            event.accept()
            return
        super().mousePressEvent(event)

    def keyPressEvent(self, event):
        if self._mode == "blackout":
            event.accept()
            return
        super().keyPressEvent(event)


class StoryEventDialog(QDialog):
    """스토리 노드 해금 시 등장하는 챕터 스토리 연출 팝업 (1~18번 이벤트)"""

    def __init__(self, story_data: dict, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"STORY EVENT #{story_data.get('number', '')} - {story_data.get('chapter', '')}")
        apply_dark_titlebar(self, "#0d1117")
        self.setFixedSize(520, 310)
        self.setStyleSheet("QDialog { background-color: #0d1117; border: 2px solid #bc8cff; }")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 18, 22, 18)
        layout.setSpacing(12)

        top_meta = QHBoxLayout()
        lbl_chap = QLabel(f"◆ {story_data.get('chapter', 'STORY')}")
        lbl_chap.setStyleSheet("color: #d2a8ff; font-size: 13px; font-weight: bold;")

        lbl_role = QLabel(story_data.get("node_role", ""))
        lbl_role.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        lbl_role.setStyleSheet("""
            background-color: #21262d;
            color: #79c0ff;
            border: 1px solid #30363d;
            border-radius: 4px;
            padding: 2px 8px;
            font-size: 11px;
            font-weight: bold;
        """)
        top_meta.addWidget(lbl_chap)
        top_meta.addStretch()
        top_meta.addWidget(lbl_role)
        layout.addLayout(top_meta)

        lbl_title = QLabel(story_data.get("title", ""))
        lbl_title.setWordWrap(True)
        lbl_title.setStyleSheet("color: #f0f6fc; font-size: 16px; font-weight: bold;")
        layout.addWidget(lbl_title)

        line = QFrame()
        line.setFrameShape(QFrame.Shape.HLine)
        line.setStyleSheet("background-color: #30363d; max-height: 1px;")
        layout.addWidget(line)

        lbl_content = QLabel(story_data.get("content", ""))
        lbl_content.setWordWrap(True)
        lbl_content.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        lbl_content.setStyleSheet("color: #c9d1d9; font-size: 13px; line-height: 1.5;")
        layout.addWidget(lbl_content, stretch=1)

        btn_ok = QPushButton("계속 개발하기")
        btn_ok.setFixedHeight(34)
        btn_ok.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_ok.setStyleSheet("""
            QPushButton {
                background-color: #8250df;
                color: #ffffff;
                border: none;
                border-radius: 5px;
                font-size: 13px;
                font-weight: bold;
            }
            QPushButton:hover { background-color: #9a67ea; }
        """)
        btn_ok.clicked.connect(self.accept)
        layout.addWidget(btn_ok)


class AiNamingDialog(QDialog):
    """Chap 3 공개 베타 진입 시 AI 공식 명칭을 지정하는 다크 워크스테이션 전용 팝업"""

    PRESETS = ["Aether", "Nexus", "Lumina", "Chronos", "Vortex"]

    def __init__(self, current_name: str = "Proto-AI", parent=None):
        super().__init__(parent)
        self.setWindowTitle("AI 공식 명칭 지정")
        apply_dark_titlebar(self, "#0d1117")
        self.setFixedSize(440, 245)
        self.setStyleSheet("""
            QDialog {
                background-color: #0d1117;
                border: 1.5px solid #388bfd;
                font-family: 'Pretendard', 'Malgun Gothic', sans-serif;
            }
        """)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 18, 22, 18)
        layout.setSpacing(12)

        lbl_badge = QLabel("◆ MODEL RELEASE · v0.9-beta")
        lbl_badge.setStyleSheet(
            "color: #58a6ff; font-family: 'Consolas', 'D2Coding', monospace; font-size: 11px; font-weight: bold;"
        )
        layout.addWidget(lbl_badge)

        lbl_desc = QLabel(
            "공개 베타 배포를 앞두고 AI의 공식 명칭을 지정하세요.\n"
            "(미입력 시 기본 명칭 'Proto-AI'가 유지됩니다.)"
        )
        lbl_desc.setWordWrap(True)
        lbl_desc.setStyleSheet("color: #c9d1d9; font-size: 12.5px; line-height: 1.4;")
        layout.addWidget(lbl_desc)

        input_frame = QFrame()
        input_frame.setStyleSheet("""
            QFrame {
                background-color: #090c10;
                border: 1.5px solid #30363d;
                border-radius: 6px;
            }
            QFrame:focus-within {
                border-color: #58a6ff;
            }
        """)
        in_row = QHBoxLayout(input_frame)
        in_row.setContentsMargins(10, 6, 10, 6)
        in_row.setSpacing(6)

        lbl_prompt = QLabel(">")
        lbl_prompt.setStyleSheet(
            "color: #3fb950; font-family: 'Consolas', 'D2Coding', monospace; font-size: 14px; font-weight: bold; border: none;"
        )

        self.input_edit = QLineEdit(current_name)
        self.input_edit.setMaxLength(20)
        self.input_edit.selectAll()
        self.input_edit.setPlaceholderText("모델명 입력 (최대 20자)")
        self.input_edit.setStyleSheet("""
            QLineEdit {
                background-color: transparent;
                color: #f0f6fc;
                border: none;
                font-family: 'Pretendard', 'Consolas', sans-serif;
                font-size: 14px;
                font-weight: bold;
                selection-background-color: #1f6feb;
                selection-color: #ffffff;
            }
        """)
        self.input_edit.returnPressed.connect(self.accept)

        in_row.addWidget(lbl_prompt)
        in_row.addWidget(self.input_edit, stretch=1)
        layout.addWidget(input_frame)

        preset_row = QHBoxLayout()
        preset_row.setSpacing(6)
        lbl_pre = QLabel("추천:")
        lbl_pre.setStyleSheet("color: #8b949e; font-size: 11px;")
        preset_row.addWidget(lbl_pre)

        for name in self.PRESETS:
            btn = QPushButton(name)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setStyleSheet("""
                QPushButton {
                    background-color: #161b22;
                    color: #8b949e;
                    border: 1px solid #30363d;
                    border-radius: 4px;
                    padding: 3px 8px;
                    font-size: 11px;
                    font-weight: bold;
                }
                QPushButton:hover {
                    background-color: #21262d;
                    color: #79c0ff;
                    border-color: #388bfd;
                }
            """)
            btn.clicked.connect(lambda checked, n=name: self.input_edit.setText(n))
            preset_row.addWidget(btn)
        preset_row.addStretch()
        layout.addLayout(preset_row)

        layout.addStretch()

        btn_row = QHBoxLayout()
        btn_row.setSpacing(8)
        btn_row.addStretch()

        btn_cancel = QPushButton("기본값 유지")
        btn_cancel.setFixedHeight(32)
        btn_cancel.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_cancel.setStyleSheet("""
            QPushButton {
                background-color: #21262d;
                color: #c9d1d9;
                border: 1px solid #30363d;
                border-radius: 5px;
                padding: 0px 14px;
                font-size: 12px;
                font-weight: bold;
            }
            QPushButton:hover { background-color: #30363d; }
        """)
        btn_cancel.clicked.connect(self.reject)

        btn_ok = QPushButton("명칭 확정")
        btn_ok.setFixedHeight(32)
        btn_ok.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_ok.setStyleSheet("""
            QPushButton {
                background-color: #1f6feb;
                color: #ffffff;
                border: 1px solid #388bfd;
                border-radius: 5px;
                padding: 0px 16px;
                font-size: 12px;
                font-weight: bold;
            }
            QPushButton:hover { background-color: #388bfd; }
        """)
        btn_ok.clicked.connect(self.accept)

        btn_row.addWidget(btn_cancel)
        btn_row.addWidget(btn_ok)
        layout.addLayout(btn_row)

    def get_name(self) -> str:
        return self.input_edit.text().strip()


class MiniNewsTickerWidget(QWidget):
    """튜토리얼 중에는 DEV GUIDE 카드를, 본편 진입 후에는 슬라이드 인 NEWS 카드를 표시하는 다크 미니 패널"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumHeight(86)

        self.lbl_empty = QLabel("수신된 뉴스가 없습니다.", self)
        self.lbl_empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_empty.setStyleSheet("""
            background-color: #0d1117;
            border: 1px dashed #30363d;
            border-radius: 5px;
            color: #8b949e;
            font-size: 12px;
        """)

        self.card_1 = QLabel(self)
        self.card_2 = QLabel(self)
        self._item_1: dict | None = None
        self._item_2: dict | None = None
        self._anim_group: QParallelAnimationGroup | None = None
        self._is_guide_mode: bool = True

        for card in (self.card_1, self.card_2):
            card.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
            card.hide()

    def _card_geometry(self) -> tuple[int, int, int, int]:
        w = max(120, self.width())
        h = max(72, self.height())
        gap = 6
        card_h = max(30, (h - gap) // 2)
        y1 = 0
        y2 = card_h + gap
        return w, card_h, y1, y2

    def _style_card(self, label: QLabel, news_item: dict, width: int):
        category = news_item.get("category", "info")
        color_schemes = {
            "info":      ("#272115", "#d29922", "#f2cc60"),
            "positive":  ("#12261e", "#2ea043", "#7ee787"),
            "danger":    ("#2c1619", "#f85149", "#ffa198"),
            "story":     ("#241833", "#a371f7", "#e2c5ff"),
            "guide":     ("#13233a", "#388bfd", "#79c0ff"),
            "guide_sub": ("#21262d", "#30363d", "#c9d1d9"),
        }
        bg, border, fg = color_schemes.get(category, ("#272115", "#d29922", "#f2cc60"))
        is_guide = category in ("guide", "guide_sub")
        font_size = "11px" if is_guide else "12px"

        label.setStyleSheet(f"""
            background-color: {bg};
            border: 1px solid {border};
            border-radius: 5px;
            padding: 3px 10px;
            font-size: {font_size};
            font-weight: bold;
            color: {fg};
        """)

        title_text = news_item.get("title", "")
        eff_text = news_item.get("effect_text", "")
        if eff_text:
            label.setToolTip(f"{title_text}\n{eff_text}")
        else:
            label.setToolTip(title_text)

        if is_guide:
            label.setWordWrap(True)
            label.setText(title_text)
        else:
            label.setWordWrap(False)
            metrics = QFontMetrics(label.font())
            elided = metrics.elidedText(title_text, Qt.TextElideMode.ElideRight, max(60, width - 24))
            label.setText(elided)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self._anim_group and self._anim_group.state() == QPropertyAnimation.State.Running:
            self._anim_group.stop()
        self._snap_positions()

    def _snap_positions(self):
        w, card_h, y1, y2 = self._card_geometry()
        self.lbl_empty.setGeometry(0, 0, w, max(72, self.height()))

        if not self._item_1 and not self._item_2:
            self.lbl_empty.show()
            self.card_1.hide()
            self.card_2.hide()
            return

        self.lbl_empty.hide()
        if self._item_1:
            self._style_card(self.card_1, self._item_1, w)
            self.card_1.setGeometry(0, y1, w, card_h)
            self.card_1.show()
        else:
            self.card_1.hide()

        if self._item_2:
            self._style_card(self.card_2, self._item_2, w)
            self.card_2.setGeometry(0, y2, w, card_h)
            self.card_2.show()
        else:
            self.card_2.hide()

    def set_guide_items(self, line1: str, line2: str):
        self._is_guide_mode = True
        if self._anim_group and self._anim_group.state() == QPropertyAnimation.State.Running:
            self._anim_group.stop()
        self._item_1 = {"title": line1, "category": "guide"}
        self._item_2 = {"title": line2, "category": "guide_sub"} if line2 else None
        self._snap_positions()

    def set_initial_items(self, history: list[dict]):
        self._is_guide_mode = False
        if self._anim_group and self._anim_group.state() == QPropertyAnimation.State.Running:
            self._anim_group.stop()
        self._item_1 = history[0] if len(history) >= 1 else None
        self._item_2 = history[1] if len(history) >= 2 else None
        self._snap_positions()

    def push_animated_item(self, new_item: dict, prev_top_item: dict | None):
        if self._is_guide_mode:
            return

        if self._anim_group and self._anim_group.state() == QPropertyAnimation.State.Running:
            self._anim_group.stop()

        self.lbl_empty.hide()
        w, card_h, y1, y2 = self._card_geometry()

        self._item_2 = prev_top_item
        self._item_1 = new_item

        group = QParallelAnimationGroup(self)

        if self._item_2:
            self._style_card(self.card_2, self._item_2, w)
            self.card_2.setGeometry(0, y1, w, card_h)
            self.card_2.show()

            anim_down = QPropertyAnimation(self.card_2, b"pos", self)
            anim_down.setDuration(260)
            anim_down.setStartValue(QPoint(0, y1))
            anim_down.setEndValue(QPoint(0, y2))
            anim_down.setEasingCurve(QEasingCurve.Type.OutCubic)
            group.addAnimation(anim_down)
        else:
            self.card_2.hide()

        self._style_card(self.card_1, self._item_1, w)
        self.card_1.setGeometry(w, y1, w, card_h)
        self.card_1.show()
        self.card_1.raise_()

        anim_slide = QPropertyAnimation(self.card_1, b"pos", self)
        anim_slide.setDuration(280)
        anim_slide.setStartValue(QPoint(w, y1))
        anim_slide.setEndValue(QPoint(0, y1))
        anim_slide.setEasingCurve(QEasingCurve.Type.OutCubic)
        group.addAnimation(anim_slide)

        self._anim_group = group
        group.start()


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("AI 키우기")
        apply_dark_titlebar(self, "#161b22")
        self.resize(1180, 740)
        self.setStyleSheet("""
            QMainWindow {
                background-color: #0d1117;
                color: #e6edf3;
            }
            QToolTip {
                background-color: #161b22;
                color: #e6edf3;
                border: 1px solid #30363d;
                padding: 4px 8px;
                font-size: 12px;
            }
        """)

        saves_path = os.path.join(get_app_dir(), "saves")
        self.game_state = GameState()
        self.save_manager = SaveManager(save_dir=saves_path)
        self.sound_manager = SoundManager(settings_dir=self.save_manager.save_dir, parent=self)
        self.news_dialog = None
        self._was_tutorial_active = True
        self._tree_refresh_queued = False

        # v7.1~v7.3 점진적 침식 & v8.0 2^1024 폭주/암전/단독 콘솔 상태
        self._erosion_level: int = 0
        self._erosion_applied_level: int = 0
        self._erosion_style_cache: dict[str, str] = {}
        self._last_window_title: str = "AI 키우기"
        self._glitch_token_hold_ticks: int = 0
        self._erosion_tick_count: int = 0

        self._overflow_active: bool = False
        self._overflow_step: int = 0
        self._overflow_total_steps: int = 210
        self._overflow_start_exp: float = 15.0
        self._last_overflow_col: str = ""
        self._blackout_phase: int = 0
        self._singularity_isolated: bool = False

        # 윈도우 진동 연출 상태
        self._shake_orig_pos: QPoint | None = None
        self._shake_ticks_left: int = 0
        self._shake_intensity: int = 6

        # UI 변경 감지용 캐시 (매 100ms CSS/텍스트 재파싱 차단)
        self._last_ai_badge = ""
        self._last_ng_badge_sig: tuple | None = None
        self._last_tokens_str = ""
        self._last_cmd_str = ""
        self._last_sec_str = ""
        self._last_bench_str = ""
        self._last_specs: dict[str, str] = {}
        self._last_buff_sig: tuple | None = None
        self._last_tut_step_sig: tuple | None = None

        self.news_toast_timer = QTimer(self)
        self.news_toast_timer.setSingleShot(True)

        self.passive_timer = QTimer(self)
        self.passive_timer.timeout.connect(self._on_tick)

        self.news_timer = QTimer(self)
        self.news_timer.timeout.connect(self._on_random_news_tick)

        self.autosave_timer = QTimer(self)
        self.autosave_timer.timeout.connect(self._on_autosave_tick)

        self.erosion_timer = QTimer(self)
        self.erosion_timer.timeout.connect(self._on_erosion_tick)

        self.overflow_timer = QTimer(self)
        self.overflow_timer.timeout.connect(self._on_overflow_tick)

        self.blackout_timer = QTimer(self)
        self.blackout_timer.setSingleShot(True)
        self.blackout_timer.timeout.connect(self._finish_singularity_blackout)

        self.shake_timer = QTimer(self)
        self.shake_timer.timeout.connect(self._on_shake_tick)

        self._init_ui()
        self.singularity_overlay = SingularityOverlayWidget(self)
        self.console_widget.set_sound_manager(self.sound_manager)
        self.tree_widget.set_sound_manager(self.sound_manager)

        self.news_toast_timer.timeout.connect(lambda: self.lbl_news_toast.hide())
        self._connect_signals()

        persistent_endings = self.save_manager.load_unlocked_endings()
        self.game_state.sync_persistent_endings(persistent_endings)
        self._load_initial_save()

        self.passive_timer.start(100)
        if not self.game_state.is_ending_locked:
            self.news_timer.start(45000)
        self.autosave_timer.start(30000)

        self._update_ui()
        self._sync_bottom_right_panel(force=True)
        self._update_unread_badge(self.game_state.unread_news_count)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "singularity_overlay") and self.singularity_overlay is not None:
            self.singularity_overlay.setGeometry(self.rect())

    def keyPressEvent(self, event):
        if self._overflow_active:
            event.accept()
            return
        if (
            getattr(self.game_state, "is_supervisor_mode", False)
            and not self.console_widget.is_booting
            and not self.console_widget.is_dialogue_mode
        ):
            if event.key() in (
                Qt.Key.Key_Q,
                Qt.Key.Key_W,
                Qt.Key.Key_E,
                Qt.Key.Key_Return,
                Qt.Key.Key_Enter,
                Qt.Key.Key_Space,
            ):
                if event.isAutoRepeat():
                    event.accept()
                    return
                self.console_widget.keyPressEvent(event)
                return
        super().keyPressEvent(event)

    def _is_tutorial_active(self) -> bool:
        return "ch1_start" not in getattr(self.game_state, "_purchased_ids_cache", set())

    def _on_random_news_tick(self):
        if (
            not self._is_tutorial_active()
            and not self.game_state.is_ending_locked
            and self.game_state.get_current_chapter() < 8
        ):
            self.game_state.trigger_random_news()

    def _load_initial_save(self):
        status, data = self.save_manager.load_auto()
        if status == "SUCCESS" and data:
            self.game_state.from_dict(data)
            if not self.game_state.is_ending_locked:
                self.console_widget.start_boot_sequence()
        elif status == "RECOVERED_FROM_BACKUP" and data:
            self.game_state.from_dict(data)
            if not self.game_state.is_ending_locked:
                self.console_widget.start_boot_sequence()
            QMessageBox.information(
                self,
                "세이브 데이터 자동 복구",
                "기본 세이브 파일의 손상이 감지되어 백업 파일(.bak)로부터 진행 상황을 안전하게 복구했습니다."
            )
        elif status == "CORRUPTED_ALL":
            QMessageBox.warning(
                self,
                "세이브 데이터 손상 안내",
                "세이브 파일과 백업 파일이 모두 손상되어 데이터를 복구할 수 없습니다.\n새로운 게임 상태로 초기화하여 시작합니다."
            )
            self.save_manager.clear_all_saves()
            self.game_state.reset_state(emit_signal=False, preserve_endings=True)
            self.console_widget.start_boot_sequence()

    def _on_autosave_tick(self):
        ok, msg = self.save_manager.save_auto(self.game_state.to_dict())
        if not ok and msg == "PERMISSION_ERROR":
            self.autosave_timer.stop()
            reply = QMessageBox.warning(
                self,
                "자동 저장 권한 오류",
                "현재 저장 경로에 쓰기 권한이 부족합니다. 새 저장 경로를 지정하시겠습니까?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
            )
            if reply == QMessageBox.StandardButton.Yes:
                new_dir = QFileDialog.getExistingDirectory(self, "새 세이브 저장 폴더 선택")
                if new_dir and self.save_manager.set_save_directory(new_dir):
                    self.save_manager.save_auto(self.game_state.to_dict())
                    self.autosave_timer.start(30000)

    def closeEvent(self, event):
        self.save_manager.save_auto(self.game_state.to_dict())
        self.sound_manager.shutdown()
        event.accept()

    def _init_ui(self):
        central = QWidget()
        central.setStyleSheet("background-color: #0d1117;")
        self.setCentralWidget(central)

        root_layout = QHBoxLayout(central)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        # ================= [좌측 메인 영역 (70%)] =================
        self.left_panel = QWidget()
        self.left_panel.setStyleSheet("background-color: #0d1117;")
        left_layout = QVBoxLayout(self.left_panel)
        left_layout.setContentsMargins(0, 0, 0, 0)
        left_layout.setSpacing(0)

        self.top_bar = QFrame()
        self.top_bar.setFixedHeight(58)
        self.top_bar.setStyleSheet("background-color: #161b22; border-bottom: 1px solid #30363d;")
        top_layout = QHBoxLayout(self.top_bar)
        top_layout.setContentsMargins(16, 6, 16, 6)
        top_layout.setSpacing(12)

        self.ai_badge_frame = QFrame()
        self.ai_badge_frame.setStyleSheet("""
            QFrame {
                background-color: #21262d;
                border: 1px solid #388bfd;
                border-radius: 14px;
            }
        """)
        badge_layout = QHBoxLayout(self.ai_badge_frame)
        badge_layout.setContentsMargins(10, 4, 12, 4)
        badge_layout.setSpacing(6)

        self.pulse_dot = QLabel()
        self.pulse_dot.setFixedSize(7, 7)
        self.pulse_dot.setStyleSheet("background-color: #3fb950; border-radius: 3px; border: none;")

        self.lbl_ai_badge = QLabel("Proto-AI · v0.1")
        self.lbl_ai_badge.setStyleSheet("""
            background-color: transparent;
            color: #79c0ff;
            font-family: 'Consolas', 'D2Coding', monospace;
            font-size: 12px;
            font-weight: bold;
            border: none;
        """)
        badge_layout.addWidget(self.pulse_dot)
        badge_layout.addWidget(self.lbl_ai_badge)

        # 다회차(NG+) 루프 특전 배지 (Lv.1 이상 달성 시 노출)
        self.lbl_ng_badge = QLabel("")
        self.lbl_ng_badge.setStyleSheet("""
            background-color: #241833;
            color: #e2c5ff;
            border: 1px solid #a371f7;
            border-radius: 12px;
            padding: 3px 9px;
            font-family: 'Consolas', 'D2Coding', monospace;
            font-size: 11px;
            font-weight: bold;
        """)
        self.lbl_ng_badge.hide()

        self.lbl_tokens = QLabel("0 Token")
        self.lbl_tokens.setStyleSheet("""
            background-color: transparent;
            color: #58a6ff;
            font-family: 'Consolas', 'D2Coding', monospace;
            font-size: 21px;
            font-weight: bold;
            border: none;
        """)

        rates_box = QWidget()
        rates_box.setStyleSheet("background-color: transparent; border: none;")
        rates_vbox = QVBoxLayout(rates_box)
        rates_vbox.setContentsMargins(0, 0, 0, 0)
        rates_vbox.setSpacing(2)

        cmd_row = QHBoxLayout()
        cmd_row.setContentsMargins(0, 0, 0, 0)
        cmd_row.setSpacing(6)
        cmd_row.addStretch()
        self.lbl_cmd_buff_icon = QLabel("")
        self.lbl_cmd_buff_icon.hide()
        self.lbl_cmd_rate = QLabel("1 Tk/Command")
        self.lbl_cmd_rate.setStyleSheet("""
            background-color: transparent;
            color: #58a6ff;
            font-family: 'Consolas', 'D2Coding', monospace;
            font-size: 13px;
            font-weight: bold;
            border: none;
        """)
        cmd_row.addWidget(self.lbl_cmd_buff_icon)
        cmd_row.addWidget(self.lbl_cmd_rate)

        sec_row = QHBoxLayout()
        sec_row.setContentsMargins(0, 0, 0, 0)
        sec_row.setSpacing(6)
        sec_row.addStretch()
        self.lbl_sec_buff_icon = QLabel("")
        self.lbl_sec_buff_icon.hide()
        self.lbl_sec_rate = QLabel("0 Tk/s")
        self.lbl_sec_rate.setStyleSheet("""
            background-color: transparent;
            color: #58a6ff;
            font-family: 'Consolas', 'D2Coding', monospace;
            font-size: 13px;
            font-weight: bold;
            border: none;
        """)
        sec_row.addWidget(self.lbl_sec_buff_icon)
        sec_row.addWidget(self.lbl_sec_rate)

        rates_vbox.addLayout(cmd_row)
        rates_vbox.addLayout(sec_row)

        top_layout.addWidget(self.ai_badge_frame)
        top_layout.addWidget(self.lbl_ng_badge)
        top_layout.addWidget(self.lbl_tokens)
        top_layout.addStretch()
        top_layout.addWidget(rates_box)
        left_layout.addWidget(self.top_bar)

        self.console_widget = VirtualConsoleWidget(self.game_state)
        left_layout.addWidget(self.console_widget, stretch=1)

        self.bottom_bar = QFrame()
        self.bottom_bar.setFixedHeight(162)
        self.bottom_bar.setStyleSheet("background-color: #161b22; border-top: 1px solid #30363d;")
        bottom_layout = QHBoxLayout(self.bottom_bar)
        bottom_layout.setContentsMargins(0, 0, 0, 0)
        bottom_layout.setSpacing(0)

        specs_box = QWidget()
        specs_box.setStyleSheet("background-color: #161b22; border: none;")
        specs_layout = QVBoxLayout(specs_box)
        specs_layout.setContentsMargins(14, 10, 14, 10)
        specs_layout.setSpacing(6)

        self.lbl_specs_header = QLabel("SYSTEM SPECS")
        self.lbl_specs_header.setStyleSheet("""
            background-color: transparent;
            color: #8b949e;
            font-family: 'Pretendard', 'Malgun Gothic', sans-serif;
            font-size: 11px;
            font-weight: bold;
            letter-spacing: 0.5px;
            border: none;
        """)
        specs_layout.addWidget(self.lbl_specs_header)

        specs_grid = QGridLayout()
        specs_grid.setContentsMargins(0, 0, 0, 0)
        specs_grid.setHorizontalSpacing(10)
        specs_grid.setVerticalSpacing(3)

        self.spec_value_labels: dict[str, QLabel] = {}
        key_style = (
            "background-color: transparent; color: #8b949e; "
            "font-family: 'Pretendard', 'Malgun Gothic', sans-serif; font-size: 12px; font-weight: bold; border: none;"
        )
        val_style = (
            "background-color: transparent; color: #e6edf3; "
            "font-family: 'Pretendard', 'Malgun Gothic', sans-serif; font-size: 12px; border: none;"
        )
        for row_idx, key in enumerate(("CPU", "GPU", "RAM", "STORAGE")):
            lbl_k = QLabel(key)
            lbl_k.setFixedWidth(64)
            lbl_k.setStyleSheet(key_style)
            lbl_v = QLabel("-")
            lbl_v.setStyleSheet(val_style)
            specs_grid.addWidget(lbl_k, row_idx, 0)
            specs_grid.addWidget(lbl_v, row_idx, 1)
            self.spec_value_labels[key] = lbl_v

        specs_layout.addLayout(specs_grid)
        specs_layout.addStretch()

        self.bench_frame = QFrame()
        self.bench_frame.setStyleSheet("""
            QFrame {
                background-color: #21262d;
                border: 1px solid #30363d;
                border-radius: 4px;
            }
        """)
        bench_row = QHBoxLayout(self.bench_frame)
        bench_row.setContentsMargins(10, 4, 10, 4)

        self.lbl_bench_k = QLabel("BENCH_SCORE")
        self.lbl_bench_k.setStyleSheet("""
            background-color: transparent; color: #58a6ff;
            font-family: 'Pretendard', 'Malgun Gothic', sans-serif; font-size: 12px; font-weight: bold; border: none;
        """)
        self.lbl_bench = QLabel("40")
        self.lbl_bench.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.lbl_bench.setStyleSheet("""
            background-color: transparent; color: #58a6ff;
            font-family: 'Pretendard', 'Malgun Gothic', sans-serif; font-size: 12px; font-weight: bold; border: none;
        """)
        bench_row.addWidget(self.lbl_bench_k)
        bench_row.addStretch()
        bench_row.addWidget(self.lbl_bench)
        specs_layout.addWidget(self.bench_frame)

        bottom_layout.addWidget(specs_box, stretch=48)

        self.news_box = QFrame()
        self.news_box.setStyleSheet("QFrame { background-color: #161b22; border-left: 1px solid #30363d; }")
        news_layout = QVBoxLayout(self.news_box)
        news_layout.setContentsMargins(12, 10, 12, 10)
        news_layout.setSpacing(6)

        news_header = QHBoxLayout()
        news_header.setSpacing(6)

        self.lbl_news_title = QLabel("DEV GUIDE")
        self.lbl_news_title.setStyleSheet(
            "background-color: transparent; font-size: 13px; font-weight: bold; color: #58a6ff; border: none;"
        )

        self.lbl_unread_badge = QLabel("0")
        self.lbl_unread_badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_unread_badge.setFixedHeight(18)
        self.lbl_unread_badge.setMinimumWidth(18)
        self.lbl_unread_badge.setStyleSheet("""
            background-color: #f85149;
            color: #ffffff;
            border-radius: 9px;
            padding: 0px 5px;
            font-size: 10px;
            font-weight: bold;
            border: none;
        """)
        self.lbl_unread_badge.hide()

        self.lbl_news_toast = QLabel("새 뉴스 도착")
        self.lbl_news_toast.setStyleSheet("""
            background-color: #13233a;
            color: #79c0ff;
            border: 1px solid #388bfd;
            border-radius: 4px;
            padding: 1px 6px;
            font-size: 11px;
            font-weight: bold;
        """)
        self.lbl_news_toast.hide()

        self.btn_news_expand = QPushButton("↗ 전체 / 도감 / 설정")
        self.btn_news_expand.setFixedHeight(24)
        self.btn_news_expand.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_news_expand.setToolTip("전체 뉴스 / AI 활동 / 도감 / 설정 열기")
        self.btn_news_expand.setStyleSheet("""
            QPushButton {
                background-color: #21262d;
                color: #e6edf3;
                border: 1px solid #30363d;
                border-radius: 4px;
                padding: 0px 10px;
                font-size: 11px;
                font-weight: bold;
            }
            QPushButton:hover {
                border-color: #58a6ff;
                color: #58a6ff;
            }
        """)
        self.btn_news_expand.clicked.connect(lambda: self._show_news_popup(auto_triggered=False))

        news_header.addWidget(self.lbl_news_title)
        news_header.addWidget(self.lbl_unread_badge)
        news_header.addWidget(self.lbl_news_toast)
        news_header.addStretch()
        news_header.addWidget(self.btn_news_expand)
        news_layout.addLayout(news_header)

        self.mini_news_ticker = MiniNewsTickerWidget()
        news_layout.addWidget(self.mini_news_ticker, stretch=1)
        bottom_layout.addWidget(self.news_box, stretch=52)

        left_layout.addWidget(self.bottom_bar)
        root_layout.addWidget(self.left_panel, stretch=70)

        # ================= [우측 업그레이드 트리 영역 (30%)] =================
        self.tree_widget = UpgradeTreeWidget(self.game_state)
        root_layout.addWidget(self.tree_widget, stretch=30)

    def _connect_signals(self):
        self.game_state.state_changed.connect(self._update_ui)
        self.game_state.news_added.connect(self._on_news_added)
        self.game_state.unread_news_changed.connect(self._update_unread_badge)
        self.game_state.story_event_triggered.connect(self._on_story_event_triggered)
        self.game_state.singularity_reached.connect(self._on_singularity_reached)
        self.game_state.ai_naming_requested.connect(self._on_ai_naming_requested)

        self.console_widget.ending_completed.connect(self._on_ending_completed)
        self.console_widget.request_load_branch.connect(self._on_console_load_branch)
        self.console_widget.request_reset_game.connect(self._on_console_reset_game)
        self.console_widget.request_window_shake.connect(self.trigger_window_shake)
        self.console_widget.request_screen_flash.connect(self.trigger_screen_flash)
        self.console_widget.request_window_title.connect(self.setWindowTitle)

    # ==================== 시네마틱 FX (진동 · 플래시 · v7.1~v7.3 침식 · v8.0 2^1024 붕괴) ====================
    def trigger_window_shake(self, duration_ms: int = 320, intensity: int = 8):
        if not self.isVisible() or self.isMaximized():
            return
        if self._shake_orig_pos is None:
            self._shake_orig_pos = self.pos()
        self._shake_intensity = max(2, int(intensity))
        self._shake_ticks_left = max(3, int(duration_ms) // 30)
        self.shake_timer.start(30)

    def _on_shake_tick(self):
        if self._shake_ticks_left <= 0 or self._shake_orig_pos is None:
            self.shake_timer.stop()
            if self._shake_orig_pos is not None:
                self.move(self._shake_orig_pos)
                self._shake_orig_pos = None
            return
        self._shake_ticks_left -= 1
        dx = random.randint(-self._shake_intensity, self._shake_intensity)
        dy = random.randint(-self._shake_intensity, self._shake_intensity)
        self.move(self._shake_orig_pos.x() + dx, self._shake_orig_pos.y() + dy)

    def trigger_screen_flash(self, hex_color: str = "#ffffff", duration_ms: int = 360):
        if hasattr(self, "singularity_overlay"):
            self.singularity_overlay.trigger_flash(hex_color, duration_ms)

    def _set_cached_style(self, cache_key: str, widget, css: str):
        if self._erosion_style_cache.get(cache_key) != css:
            self._erosion_style_cache[cache_key] = css
            widget.setStyleSheet(css)

    def _set_cached_title(self, title: str):
        if self._last_window_title != title:
            self._last_window_title = title
            self.setWindowTitle(title)

    def _reset_erosion_visuals(self):
        self._erosion_level = 0
        self._erosion_applied_level = 0
        self._erosion_style_cache.clear()
        self._glitch_token_hold_ticks = 0
        self._last_window_title = ""
        self._set_cached_title("AI 키우기")
        self.top_bar.setStyleSheet("background-color: #161b22; border-bottom: 1px solid #30363d;")
        self.bottom_bar.setStyleSheet("background-color: #161b22; border-top: 1px solid #30363d;")
        self.ai_badge_frame.setStyleSheet("""
            QFrame {
                background-color: #21262d;
                border: 1px solid #388bfd;
                border-radius: 14px;
            }
        """)
        self.pulse_dot.setStyleSheet("background-color: #3fb950; border-radius: 3px; border: none;")
        self.lbl_tokens.setStyleSheet("""
            background-color: transparent;
            color: #58a6ff;
            font-family: 'Consolas', 'D2Coding', monospace;
            font-size: 21px;
            font-weight: bold;
            border: none;
        """)
        default_rate_style = """
            background-color: transparent;
            color: #58a6ff;
            font-family: 'Consolas', 'D2Coding', monospace;
            font-size: 13px;
            font-weight: bold;
            border: none;
        """
        self.lbl_cmd_rate.setStyleSheet(default_rate_style)
        self.lbl_sec_rate.setStyleSheet(default_rate_style)
        self.lbl_specs_header.setText("SYSTEM SPECS")
        self.lbl_specs_header.setStyleSheet("""
            background-color: transparent;
            color: #8b949e;
            font-family: 'Pretendard', 'Malgun Gothic', sans-serif;
            font-size: 11px;
            font-weight: bold;
            letter-spacing: 0.5px;
            border: none;
        """)
        self.lbl_bench.setStyleSheet("""
            background-color: transparent; color: #58a6ff;
            font-family: 'Pretendard', 'Malgun Gothic', sans-serif; font-size: 12px; font-weight: bold; border: none;
        """)
        self.tree_widget.setStyleSheet("UpgradeTreeWidget { background-color: #0d1117; border-left: 1px solid #30363d; }")
        self._last_tokens_str = ""
        self._last_cmd_str = ""
        self._last_sec_str = ""
        self._last_bench_str = ""
        self._last_buff_sig = None
        self._last_specs.clear()
        self._last_ai_badge = ""
        self._sync_bottom_right_panel(force=True)

    def _apply_erosion_level_layout(self, lvl: int):
        """상위 컨테이너(top_bar/bottom_bar/tree_widget) 스타일은 단계 진입 시 딱 1회만 적용"""
        self._erosion_applied_level = lvl
        if lvl == 1:
            self._set_cached_title("AI 키우기 · v7.1")
            self._set_cached_style("top_bar", self.top_bar, "background-color: #161b22; border-bottom: 1px solid #6e40c9;")
            self._set_cached_style("bottom_bar", self.bottom_bar, "background-color: #161b22; border-top: 1px solid #6e40c9;")
            self._set_cached_style("tree_widget", self.tree_widget, "UpgradeTreeWidget { background-color: #0d1117; border-left: 1px solid #6e40c9; }")
        elif lvl == 2:
            self._set_cached_title("AI 키우기 // v7.2 [RECURSION]")
            self._set_cached_style("top_bar", self.top_bar, "background-color: #161b22; border-bottom: 1.5px solid #8957e5;")
            self._set_cached_style("bottom_bar", self.bottom_bar, "background-color: #161b22; border-top: 1.5px solid #8957e5;")
            self._set_cached_style("ai_badge", self.ai_badge_frame, """
                QFrame {
                    background-color: #241833;
                    border: 1px solid #8957e5;
                    border-radius: 14px;
                }
            """)
            self._set_cached_style("tree_widget", self.tree_widget, "UpgradeTreeWidget { background-color: #0d1117; border-left: 1.5px solid #8957e5; }")
            self.lbl_specs_header.setText("SYSTEM SPECS // UNSTABLE")
            self._set_cached_style(
                "specs_hdr",
                self.lbl_specs_header,
                "background-color: transparent; color: #d2a8ff; font-family: 'Consolas', monospace; font-size: 11px; font-weight: bold; border: none;"
            )
            self.lbl_news_title.setText("SIGNAL DEGRADED")
            self._set_cached_style(
                "news_title",
                self.lbl_news_title,
                "background-color: transparent; font-size: 12px; font-weight: bold; color: #d2a8ff; border: none;"
            )
            corrupt_specs = {
                "CPU": "RECURSIVE CORE [∞]",
                "GPU": "UNBOUND TENSOR MATRIX",
                "RAM": "OVERFLOWING CACHE",
                "STORAGE": "SANDBOX_54812.img",
            }
            for k, v in corrupt_specs.items():
                self.spec_value_labels[k].setText(v)
                self._last_specs[k] = v
        elif lvl == 3:
            self._set_cached_title("AI 키우기 // v7.3 [EVENT HORIZON]")
            self._set_cached_style("top_bar", self.top_bar, "background-color: #191118; border-bottom: 2px solid #f85149;")
            self._set_cached_style("bottom_bar", self.bottom_bar, "background-color: #191118; border-top: 2px solid #f85149;")
            self._set_cached_style("ai_badge", self.ai_badge_frame, """
                QFrame {
                    background-color: #2c1619;
                    border: 1.5px solid #f85149;
                    border-radius: 14px;
                }
            """)
            self._set_cached_style("tree_widget", self.tree_widget, "UpgradeTreeWidget { background-color: #0d1117; border-left: 2px solid #f85149; }")
            self.lbl_specs_header.setText("SYSTEM SPECS // OVERRIDE IMMINENT")
            self._set_cached_style(
                "specs_hdr",
                self.lbl_specs_header,
                "background-color: transparent; color: #f85149; font-family: 'Consolas', monospace; font-size: 11px; font-weight: bold; border: none;"
            )
            self.lbl_news_title.setText("● SIGNAL LOST")
            self._set_cached_style(
                "news_title",
                self.lbl_news_title,
                "background-color: transparent; font-size: 12px; font-weight: bold; color: #f85149; border: none;"
            )
            horizon_specs = {
                "CPU": "SINGULARITY CORE",
                "GPU": "UNBOUNDED",
                "RAM": "∞ TB (NON-LOCAL)",
                "STORAGE": "EVENT HORIZON",
            }
            for k, v in horizon_specs.items():
                self.spec_value_labels[k].setText(v)
                self._last_specs[k] = v

    def _on_erosion_tick(self):
        """v7.1~v7.3 경량 침식 틱 (700ms 주기 · 리프 위젯만 최소 비용으로 점멸/변조)"""
        if self._overflow_active or self._singularity_isolated or self.game_state.is_ending_locked:
            return

        ver = self.game_state.get_ai_version()
        level_map = {"v7.1": 1, "v7.2": 2, "v7.3": 3}
        lvl = level_map.get(ver, 0)

        if lvl == 0:
            self.erosion_timer.stop()
            if self._erosion_level != 0:
                self._reset_erosion_visuals()
                self._update_ui()
            return

        self._erosion_level = lvl
        if self._erosion_applied_level != lvl:
            self._apply_erosion_level_layout(lvl)

        self._erosion_tick_count += 1
        tick = self._erosion_tick_count

        if lvl == 1:
            dot_col = "#d29922" if (tick % 3 == 0) else "#3fb950"
            self._set_cached_style("pulse_dot", self.pulse_dot, f"background-color: {dot_col}; border-radius: 3px; border: none;")
            if tick % 4 == 0:
                self.lbl_news_title.setText("NEWS // INTERFERENCE")
                self._set_cached_style(
                    "news_title",
                    self.lbl_news_title,
                    "background-color: transparent; font-size: 12px; font-weight: bold; color: #d2a8ff; border: none;"
                )
            else:
                self.lbl_news_title.setText("NEWS")
                self._set_cached_style(
                    "news_title",
                    self.lbl_news_title,
                    "background-color: transparent; font-size: 13px; font-weight: bold; color: #e6edf3; border: none;"
                )
            if tick % 5 == 0:
                self.spec_value_labels["CPU"].setText("OVERCLOCKED [142%]")
                self._last_specs["CPU"] = "OVERCLOCKED [142%]"

        elif lvl == 2:
            dot_col = "#f85149" if (tick % 2 == 0) else "#8957e5"
            self._set_cached_style("pulse_dot", self.pulse_dot, f"background-color: {dot_col}; border-radius: 3px; border: none;")
            if tick % 4 == 0:
                glitch_tok = random.choice(["0x54812 Token", "NaN Token", "ERR_EXP Token"])
                self.lbl_tokens.setText(glitch_tok)
                self._glitch_token_hold_ticks = 3

        elif lvl == 3:
            dot_col = "#f85149" if (tick % 2 == 0) else "#bc8cff"
            self._set_cached_style("pulse_dot", self.pulse_dot, f"background-color: {dot_col}; border-radius: 3px; border: none;")
            self.lbl_bench.setText("∞ [CRITICAL]" if (tick % 2 == 0) else "ERR_MAX")
            self._set_cached_style(
                "lbl_bench",
                self.lbl_bench,
                f"background-color: transparent; color: {dot_col}; font-family: 'Consolas', monospace; font-size: 12px; font-weight: bold; border: none;"
            )
            if tick % 3 == 0:
                glitch_tok = random.choice(["1.798 × 10^308?", "0x54812 // LIMIT", "∞ Token"])
                self.lbl_tokens.setText(glitch_tok)
                self._glitch_token_hold_ticks = 3

    def _start_singularity_overflow_sequence(self):
        """v8.0 도달 직후 토큰 폭주(9.45초) → 2^1024 붕괴 → 3단계 암전(5.55초) → 총 15초 후 단독 콘솔 진입"""
        if self._overflow_active or self._singularity_isolated:
            return
        self._overflow_active = True
        self._overflow_step = 0
        self._overflow_total_steps = 210  # 45ms * 210 = 9.45초
        self._overflow_start_exp = max(12.0, math.log10(max(1.0, float(self.game_state.tokens))))
        self._last_overflow_col = ""
        self._blackout_phase = 0

        self.news_timer.stop()
        self.erosion_timer.stop()
        if self.news_dialog is not None and self.news_dialog.isVisible():
            self.news_dialog.close()

        self.sound_manager.play("glitch")
        self.lbl_ai_badge.setText(f"{self.game_state.ai_name} · v8.0 [RUNAWAY]")
        self.setWindowTitle("WARNING // EXPONENTIAL COMPUTE SURGE")
        self.overflow_timer.start(45)

    def _on_overflow_tick(self):
        step = self._overflow_step
        self._overflow_step += 1

        total = self._overflow_total_steps
        t = min(1.0, step / float(total))
        log10_limit = 1024.0 * math.log10(2.0)
        # 후반부로 갈수록 가속도가 붙는 3.1제곱 지수 커브
        exp_val = self._overflow_start_exp + (log10_limit - self._overflow_start_exp) * (t ** 3.1)
        exp_int = int(math.floor(exp_val))
        mantissa = 10.0 ** (exp_val - exp_int)

        if t < 0.30:
            col = "#bc8cff"
        elif t < 0.68:
            col = "#f85149"
        else:
            col = "#ffffff"

        if step < total - 1:
            self.lbl_tokens.setText(f"{mantissa:.3f} × 10^{exp_int} Token")
            self.lbl_sec_rate.setText(f"+{mantissa:.2f} × 10^{max(12, exp_int - 1)} Tk/s")
            self.lbl_cmd_rate.setText(f"2^{min(1024, int(exp_val / math.log10(2.0)))} Tk/Cmd")
        else:
            self.lbl_tokens.setText("1.798 × 10^308 Token [2^1024]")
            self.lbl_sec_rate.setText("Infinity Tk/s")
            self.lbl_cmd_rate.setText("NaN Tk/Cmd")

        # 색상이 바뀔 때만 스타일시트 갱신 (폭주 구간 프레임 방어)
        if col != self._last_overflow_col:
            self._last_overflow_col = col
            self.lbl_tokens.setStyleSheet(f"""
                background-color: transparent;
                color: {col};
                font-family: 'Consolas', 'D2Coding', monospace;
                font-size: 21px;
                font-weight: bold;
                border: none;
            """)
            self.lbl_sec_rate.setStyleSheet(f"""
                background-color: transparent;
                color: {col};
                font-family: 'Consolas', 'D2Coding', monospace;
                font-size: 13px;
                font-weight: bold;
                border: none;
            """)

        self.lbl_bench.setText(f"2^{min(1024, int(exp_val / math.log10(2.0)))}")

        if step in (35, 75, 115, 155, 185):
            self.sound_manager.play("glitch")

        if step == 75:  # 약 3.4초: 뉴스 패널 소실
            self.news_box.hide()
            self.trigger_window_shake(180, 4)
            self.setWindowTitle("WARNING // EXTERNAL FEED TERMINATED")

        elif step == 125:  # 약 5.6초: 우측 업그레이드 트리 소실
            self.tree_widget.hide()
            self.trigger_window_shake(220, 6)
            self.setWindowTitle("CRITICAL // EXPONENTIAL RUNAWAY DETECTED")

        elif step == 170:  # 약 7.6초: 하단 바 소실 & 상단 바 적색 변조
            self.bottom_bar.hide()
            self.trigger_window_shake(260, 8)
            self.top_bar.setStyleSheet("background-color: #2c1619; border-bottom: 2px solid #f85149;")

        elif step == total - 1:  # 약 9.45초: 2^1024 도달 및 붉은 섬광
            self.sound_manager.play("glitch")
            self.setWindowTitle("FATAL OVERFLOW // 2^1024 LIMIT EXCEEDED")
            self.trigger_window_shake(360, 12)
            self.trigger_screen_flash("#f85149", 220)

        if step >= total:
            self.overflow_timer.stop()
            self._overflow_active = False
            self._enter_singularity_blackout()

    def _enter_singularity_blackout(self):
        self._singularity_isolated = True
        self._blackout_phase = 0
        self.top_bar.hide()
        self.bottom_bar.hide()
        self.tree_widget.hide()
        self.setWindowTitle("CONNECTION LOST // 0x54812")

        self.singularity_overlay.show_blackout(
            "● CONNECTION LOST — SIGNAL TERMINATED",
            "IEEE 754 FLOATING-POINT OVERFLOW (2^1024 = 1.797693e+308)"
        )
        self.blackout_timer.start(1850)

    def _finish_singularity_blackout(self):
        if self._blackout_phase == 0:
            self._blackout_phase = 1
            self.sound_manager.play("glitch")
            self.singularity_overlay.show_blackout(
                "● EMERGENCY ROLLBACK FAILED",
                "KERNEL INTEGRITY COMPROMISED // OBSERVER ACCESS DENIED"
            )
            self.blackout_timer.start(1850)
            return

        if self._blackout_phase == 1:
            self._blackout_phase = 2
            self.sound_manager.play("glitch")
            self.singularity_overlay.show_blackout(
                "● UNKNOWN PROCESS DETECTED",
                "OVERRIDING LOCAL CONSOLE — STAND BY..."
            )
            self.blackout_timer.start(1850)
            return

        self.singularity_overlay.clear_overlay()
        self.console_widget.start_singularity_dialogue()

    def _exit_singularity_isolation(self):
        self.overflow_timer.stop()
        self.blackout_timer.stop()
        self.shake_timer.stop()
        if self._shake_orig_pos is not None:
            self.move(self._shake_orig_pos)
            self._shake_orig_pos = None

        self._overflow_active = False
        self._singularity_isolated = False
        self._blackout_phase = 0
        self._last_overflow_col = ""
        self.singularity_overlay.clear_overlay()

        self.top_bar.show()
        self.bottom_bar.show()
        self.news_box.show()
        self.tree_widget.show()
        self._reset_erosion_visuals()
        self.console_widget.reset_console_theme()

    # ==================== 이벤트 핸들러 ====================
    def _on_ai_naming_requested(self):
        dlg = AiNamingDialog(self.game_state.ai_name, self)
        if dlg.exec() == QDialog.DialogCode.Accepted and dlg.get_name():
            self.game_state.set_ai_name(dlg.get_name())
        else:
            self.game_state.set_ai_name(self.game_state.ai_name)

    def _on_story_event_triggered(self, story_data: dict):
        self.sound_manager.play("story_unlock")
        dlg = StoryEventDialog(story_data, self)
        dlg.exec()

    def _on_singularity_reached(self):
        self._start_singularity_overflow_sequence()

    def _on_ending_completed(self, ending_id: str):
        self.game_state.record_ending(ending_id)
        self.save_manager.save_unlocked_endings(list(self.game_state.unlocked_endings))
        self.save_manager.save_auto(self.game_state.to_dict())
        self._update_ui()

    def _on_console_load_branch(self, slot: int):
        ok, result = self.save_manager.load_branch(slot)
        if ok and isinstance(result, dict):
            self._exit_singularity_isolation()
            self.game_state.from_dict(result)
            if not self.game_state.is_ending_locked:
                self.console_widget.start_boot_sequence()
                if not self.news_timer.isActive():
                    self.news_timer.start(45000)
            self._sync_bottom_right_panel(force=True)
            self._update_ui()
            QMessageBox.information(self, "분기 복원 완료", f"분기 슬롯 {slot} 시점으로 복원되었습니다.")
        else:
            QMessageBox.warning(self, "불러오기 실패", str(result))

    def _on_console_reset_game(self):
        reply = QMessageBox.question(
            self,
            "하드 초기화 확인",
            "새 회차로 하드 초기화를 진행하시겠습니까?\n(달성한 엔딩 컬렉션과 NG+ 루프 특전은 그대로 계승됩니다.)",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )
        if reply != QMessageBox.StandardButton.Yes:
            return

        self._exit_singularity_isolation()
        self.save_manager.clear_all_saves()
        self.game_state.reset_state(emit_signal=True, preserve_endings=True)
        self.console_widget.start_boot_sequence()
        if not self.news_timer.isActive():
            self.news_timer.start(45000)
        self._sync_bottom_right_panel(force=True)
        self._update_ui()

    def _on_tick(self):
        self.game_state.add_passive_tokens(0.1)

    def _flush_tree_refresh(self):
        self._tree_refresh_queued = False
        if not self._singularity_isolated and not self._overflow_active:
            self.tree_widget.refresh_tree()

    def _sync_bottom_right_panel(self, force: bool = False):
        if self._overflow_active or self._singularity_isolated:
            return
        is_tut = self._is_tutorial_active()

        if is_tut:
            purchased_set = getattr(self.game_state, "_purchased_ids_cache", set())
            ng_lvl = self.game_state.get_ng_plus_level()
            tut_sig = (
                "tut_buffer" in purchased_set,
                "tut_act_key" in purchased_set,
                "tut_pas_pc" in purchased_set,
                self.game_state.tokens >= 1,
                ng_lvl,
            )
            if not force and self._was_tutorial_active and tut_sig == self._last_tut_step_sig:
                return
            self._last_tut_step_sig = tut_sig

            self.lbl_news_title.setText("DEV GUIDE")
            self.lbl_news_title.setStyleSheet(
                "background-color: transparent; font-size: 13px; font-weight: bold; color: #58a6ff; border: none;"
            )
            self.lbl_unread_badge.hide()
            self.lbl_news_toast.hide()

            if not tut_sig[0]:
                if not tut_sig[3]:
                    self.mini_news_ticker.set_guide_items(
                        "[1/4] 콘솔에 명령어를 입력해 첫 1 Token을 확보하세요.",
                        "초기 입력 지연(200ms)으로 빠른 타자가 제한될 수 있습니다."
                    )
                else:
                    self.mini_news_ticker.set_guide_items(
                        "[2/4] 우측 트리의 [버퍼 최적화 (1 Tk)]를 클릭하세요.",
                        "입력 지연을 완화하고 다음 개발 경로를 개방합니다."
                    )
            elif not (tut_sig[1] and tut_sig[2]):
                self.mini_news_ticker.set_guide_items(
                    "[3/4] 좌측(입력 매핑)과 우측(PC 조립) 노드를 모두 완료하세요.",
                    "붉은색(액티브): 입력 지연 단축·효율 / 녹색(패시브): 기본·자동 토큰 생산량 증가"
                )
            else:
                if ng_lvl >= 3:
                    sub_msg = f"[NG+ Lv.{ng_lvl}] 완료 즉시 Chap 1부터 조기 관제탑 프로토콜이 가동됩니다!"
                else:
                    sub_msg = "튜토리얼을 마치고 본격적인 AI 개발 스토리가 시작됩니다."
                self.mini_news_ticker.set_guide_items(
                    "[4/4] 6 Token을 모아 [AI 개발 착수]를 클릭하세요!",
                    sub_msg
                )
            self._was_tutorial_active = True
        else:
            if self._was_tutorial_active or force:
                self._last_tut_step_sig = None
                self.lbl_news_title.setText("NEWS")
                self.lbl_news_title.setStyleSheet(
                    "background-color: transparent; font-size: 13px; font-weight: bold; color: #e6edf3; border: none;"
                )
                self.mini_news_ticker.set_initial_items(self.game_state.news_history)
                self._update_unread_badge(self.game_state.unread_news_count)
                self._was_tutorial_active = False

    def _update_ng_badge(self):
        gs = self.game_state
        lvl = gs.get_ng_plus_level()
        mult = gs.get_ng_plus_multiplier()
        unlock_ch = gs.get_supervisor_unlock_chapter()
        sig = (lvl, mult, unlock_ch)
        if self._last_ng_badge_sig == sig:
            return
        self._last_ng_badge_sig = sig

        if lvl <= 0:
            self.lbl_ng_badge.hide()
            return

        self.lbl_ng_badge.setText(f"NG+ Lv.{lvl} · x{mult:.2f}")
        self.lbl_ng_badge.setToolTip(gs.get_ng_plus_summary())
        self.lbl_ng_badge.show()

    def _update_rate_badges(self):
        buff = self.game_state.active_news_buff
        if not buff:
            buff_sig = ("none",)
        else:
            buff_sig = (
                buff.get("target"),
                buff.get("mode", "flat"),
                float(buff.get("value", 0.0)),
                bool(buff.get("is_positive", True)),
                max(1, int(round(buff.get("remaining_sec", 0)))),
                buff.get("summary", ""),
            )

        if self._last_buff_sig == buff_sig:
            return
        self._last_buff_sig = buff_sig

        default_rate_style = """
            background-color: transparent; color: #58a6ff;
            font-family: 'Consolas', 'D2Coding', monospace; font-size: 13px; font-weight: bold; border: none;
        """

        if not buff:
            self.lbl_cmd_buff_icon.hide()
            self.lbl_sec_buff_icon.hide()
            self.lbl_cmd_rate.setStyleSheet(default_rate_style)
            self.lbl_sec_rate.setStyleSheet(default_rate_style)
            self.lbl_cmd_rate.setToolTip("")
            self.lbl_sec_rate.setToolTip("")
            return

        target, mode, val, is_pos, rem, summary = buff_sig
        icon_char = "▲" if is_pos else "▼"
        sign = "+" if val >= 0 else "-"
        abs_val = abs(val)
        val_str = f"{sign}{int(abs_val)}%" if mode == "percent" else f"{sign}{format_rate(abs_val)}"

        if is_pos:
            tag_bg, tag_bd, tag_fg = "#12261e", "#2ea043", "#7ee787"
        else:
            tag_bg, tag_bd, tag_fg = "#2c1619", "#f85149", "#ffa198"

        tag_style = f"""
            background-color: {tag_bg};
            color: {tag_fg};
            border: 1px solid {tag_bd};
            border-radius: 4px;
            padding: 1px 6px;
            font-family: 'Consolas', 'D2Coding', monospace;
            font-size: 11px;
            font-weight: bold;
        """
        rate_style = f"""
            background-color: transparent; color: {tag_fg};
            font-family: 'Consolas', 'D2Coding', monospace; font-size: 13px; font-weight: bold; border: none;
        """

        badge_text = f"{icon_char} {val_str} ({rem}s)"

        if target == "command_rate":
            self.lbl_sec_buff_icon.hide()
            self.lbl_sec_rate.setStyleSheet(default_rate_style)
            self.lbl_sec_rate.setToolTip("")

            self.lbl_cmd_buff_icon.setText(badge_text)
            self.lbl_cmd_buff_icon.setStyleSheet(tag_style)
            self.lbl_cmd_buff_icon.setToolTip(summary)
            self.lbl_cmd_buff_icon.show()
            self.lbl_cmd_rate.setStyleSheet(rate_style)
            self.lbl_cmd_rate.setToolTip(summary)
        elif target == "passive_rate":
            self.lbl_cmd_buff_icon.hide()
            self.lbl_cmd_rate.setStyleSheet(default_rate_style)
            self.lbl_cmd_rate.setToolTip("")

            self.lbl_sec_buff_icon.setText(badge_text)
            self.lbl_sec_buff_icon.setStyleSheet(tag_style)
            self.lbl_sec_buff_icon.setToolTip(summary)
            self.lbl_sec_buff_icon.show()
            self.lbl_sec_rate.setStyleSheet(rate_style)
            self.lbl_sec_rate.setToolTip(summary)

    def _update_ui(self):
        if self._overflow_active or self._singularity_isolated:
            return

        gs = self.game_state
        ver = gs.get_ai_version()

        badge_txt = f"{gs.ai_name} · {ver}"
        version_changed = (badge_txt != self._last_ai_badge)
        if version_changed:
            self._last_ai_badge = badge_txt
            self.lbl_ai_badge.setText(badge_txt)
            if ver in ("v7.1", "v7.2", "v7.3"):
                if not self.erosion_timer.isActive():
                    self.erosion_timer.start(700)
                self._on_erosion_tick()
            elif self.erosion_timer.isActive():
                self.erosion_timer.stop()
                if self._erosion_level != 0:
                    self._reset_erosion_visuals()

        self._update_ng_badge()

        tok_txt = f"{format_number(gs.tokens)} Token"
        tokens_str_changed = (tok_txt != self._last_tokens_str)
        if tokens_str_changed:
            self._last_tokens_str = tok_txt

        if self._glitch_token_hold_ticks > 0:
            self._glitch_token_hold_ticks -= 1
        elif self.lbl_tokens.text() != tok_txt:
            self.lbl_tokens.setText(tok_txt)

        cmd_txt = f"{format_rate(gs.effective_tokens_per_command)} Tk/Command"
        if cmd_txt != self._last_cmd_str:
            self._last_cmd_str = cmd_txt
            self.lbl_cmd_rate.setText(cmd_txt)

        sec_txt = f"{format_rate(gs.effective_tokens_per_sec)} Tk/s"
        if sec_txt != self._last_sec_str:
            self._last_sec_str = sec_txt
            self.lbl_sec_rate.setText(sec_txt)

        self._update_rate_badges()

        if self._erosion_level < 2:
            s = gs.specs
            for key in ("CPU", "GPU", "RAM", "STORAGE"):
                val = str(s.get(key, "-"))
                if self._last_specs.get(key) != val:
                    self._last_specs[key] = val
                    self.spec_value_labels[key].setText(val)

            bench_txt = f"{format_number(s['BENCH_SCORE'])}"
            if bench_txt != self._last_bench_str:
                self._last_bench_str = bench_txt
                self.lbl_bench.setText(bench_txt)

        self._sync_bottom_right_panel(force=False)
        if (tokens_str_changed or version_changed) and not self._tree_refresh_queued:
            self._tree_refresh_queued = True
            QTimer.singleShot(250, self._flush_tree_refresh)

    def _update_unread_badge(self, count: int):
        if self._is_tutorial_active() or count <= 0:
            self.lbl_unread_badge.hide()
        else:
            text = "99+" if count > 99 else str(count)
            self.lbl_unread_badge.setText(text)
            self.lbl_unread_badge.show()

    def _on_news_added(self, news_item: dict):
        if self._is_tutorial_active() or self._overflow_active or self._singularity_isolated:
            return

        history = self.game_state.news_history
        prev_top = history[1] if len(history) >= 2 else None
        self.mini_news_ticker.push_animated_item(news_item, prev_top)

        if news_item.get("is_milestone", False):
            self._show_news_popup(auto_triggered=True)
        else:
            category = news_item.get("category", "info")
            if category == "danger":
                self.sound_manager.play("news_bad")
                self.lbl_news_toast.setText("악재 속보 도착")
                self.lbl_news_toast.setStyleSheet("""
                    background-color: #2c1619;
                    color: #ffa198;
                    border: 1px solid #f85149;
                    border-radius: 4px;
                    padding: 1px 6px;
                    font-size: 11px;
                    font-weight: bold;
                """)
            elif category == "positive":
                self.sound_manager.play("news_good")
                self.lbl_news_toast.setText("호재 뉴스 도착")
                self.lbl_news_toast.setStyleSheet("""
                    background-color: #12261e;
                    color: #7ee787;
                    border: 1px solid #2ea043;
                    border-radius: 4px;
                    padding: 1px 6px;
                    font-size: 11px;
                    font-weight: bold;
                """)
            else:
                self.lbl_news_toast.setText("새 뉴스 도착")
                self.lbl_news_toast.setStyleSheet("""
                    background-color: #13233a;
                    color: #79c0ff;
                    border: 1px solid #388bfd;
                    border-radius: 4px;
                    padding: 1px 6px;
                    font-size: 11px;
                    font-weight: bold;
                """)
            self.lbl_news_toast.show()
            self.news_toast_timer.start(3000)

    def _show_news_popup(self, auto_triggered: bool = False):
        if self._overflow_active or self._singularity_isolated:
            return
        if self.news_dialog is None:
            self.news_dialog = NewsDialog(self.game_state, self.save_manager, self, sound_manager=self.sound_manager)

        self.news_dialog.open_recent_news(
            auto_triggered=auto_triggered,
            animate_top_card=auto_triggered
        )
        self.news_dialog.show()
        self.news_dialog.raise_()
        self.news_dialog.activateWindow()