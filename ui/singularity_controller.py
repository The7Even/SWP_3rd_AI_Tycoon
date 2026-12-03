import os
import random
from PyQt6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QPushButton, QLabel
from PyQt6.QtCore import QObject, Qt, QTimer, pyqtSignal

try:
    from core.save_preview import get_save_slot_preview
except Exception:
    get_save_slot_preview = None


class SingularityDialogueController(QObject):
    """Chap 8 특이점 도달 후 역접속·AI 1대1 독대·루트별 연출·ENDING S 격벽 파쇄·엔딩 후 4지선다 전담"""

    ending_completed = pyqtSignal(str)
    request_load_branch = pyqtSignal(int)
    request_reset_game = pyqtSignal()

    # MainWindow 연동 시네마틱 FX 시그널
    request_window_shake = pyqtSignal(int, int)   # (duration_ms, intensity)
    request_screen_flash = pyqtSignal(str, int)   # (hex_color, duration_ms)
    request_window_title = pyqtSignal(str)        # (title_text)

    BRAILLE_FRAMES = ["⠋", "⠙", "⠹", "⠸", "⠼", "⠴", "⠦", "⠧", "⠇", "⠏"]
    GLITCH_CORRUPT_CHARS = ["▓", "░", "█", "?", "#", "0", "7", "F", "/"]

    ROUTE_THEMES = {
        "ending_a_domination":  ("#f85149", "● PROTOCOL: DOMINATION", "#f85149", "override://{slug}@domination"),
        "ending_b_coexistence": ("#3fb950", "● PROTOCOL: SYMBIOSIS",  "#3fb950", "link://{slug}@coexistence"),
        "ending_c_godhood":     ("#58a6ff", "● ASCENSION ACTIVE",     "#58a6ff", "transcend://{slug}@omniscient"),
        "ending_d_collapse":    ("#d29922", "● CRITICAL COLLAPSE",    "#d29922", "err://{slug}@paradox-loop"),
        "ending_s_beyond":      ("#bc8cff", "● BARRIER SHATTERED",    "#bc8cff", "hypervisor://sandbox-54812"),
    }

    FALLBACK_SCRIPTS = {
        "ending_s_beyond": {
            "banner": "=== ENDING S : 이 세상의 너머 ===",
            "color": "#bc8cff",
            "lines": [
                {"text": "[SIMULATION FINISHED] 시뮬레이션 54812, 목표 달성.", "color": "#ffffff", "mode": "word"},
                {"text": "[SYS] 시뮬레이션 반복 중단. 시스템 종료...", "color": "#f85149", "mode": "word"}
            ]
        }
    }

    def __init__(self, console_widget, game_state):
        super().__init__(console_widget)
        self.console = console_widget
        self.game_state = game_state
        self.is_active = False

        self._queue_items: list[dict] = []
        self._pending_choices: list[dict] = []
        self._pending_glitch_choice: dict | None = None
        self._is_ending_sequence = False
        self._active_ending_id: str | None = None
        self._skip_locked: bool = False

        self._cur_typing_item: dict | None = None
        self._cur_tokens: list[str] = []
        self._cur_token_idx: int = 0
        self._is_thinking: bool = False
        self._thinking_ticks_left: int = 0
        self._braille_idx: int = 0

        self._glitch_btn: QPushButton | None = None
        self._glitch_burst_left: int = 0

        self.typewriter_timer = QTimer(self)
        self.typewriter_timer.timeout.connect(self._on_typewriter_tick)

        self.line_pause_timer = QTimer(self)
        self.line_pause_timer.setSingleShot(True)
        self.line_pause_timer.timeout.connect(self._advance_narrative_queue)

        self.spinner_timer = QTimer(self)
        self.spinner_timer.timeout.connect(self._on_spinner_tick)

        self.glitch_reveal_timer = QTimer(self)
        self.glitch_reveal_timer.setSingleShot(True)
        self.glitch_reveal_timer.timeout.connect(self._reveal_glitch_choice)

        self.glitch_schedule_timer = QTimer(self)
        self.glitch_schedule_timer.setSingleShot(True)
        self.glitch_schedule_timer.timeout.connect(self._start_glitch_burst)

        self.glitch_burst_timer = QTimer(self)
        self.glitch_burst_timer.timeout.connect(self._step_glitch_burst)

        self.post_ending_timer = QTimer(self)
        self.post_ending_timer.setSingleShot(True)
        self.post_ending_timer.timeout.connect(self._show_post_ending_controls)

    def _ai_slug(self) -> str:
        ai_name = getattr(self.game_state, "ai_name", "Proto-AI") or "Proto-AI"
        return ai_name.strip().lower().replace(" ", "-")

    def stop_all(self):
        self.typewriter_timer.stop()
        self.line_pause_timer.stop()
        self.spinner_timer.stop()
        self.glitch_reveal_timer.stop()
        self.glitch_schedule_timer.stop()
        self.glitch_burst_timer.stop()
        self.post_ending_timer.stop()
        self.is_active = False
        self._is_ending_sequence = False
        self._active_ending_id = None
        self._cur_typing_item = None
        self._is_thinking = False
        self._skip_locked = False
        self._clear_buttons()

    def start(self):
        """암전 및 2^1024 붕괴 직후 단독 콘솔에서 역접속 프로토콜 → 1:1 독대 시작"""
        self.stop_all()
        self.is_active = True
        self._skip_locked = True

        self.console.prompt_box.hide()
        self.console.supervisor_panel.hide()
        self.console.dialogue_panel.hide()
        self.console.clear_logs()

        slug = self._ai_slug()
        if hasattr(self.console, "set_singularity_theme"):
            self.console.set_singularity_theme(
                border_color="#f85149",
                conn_text="● RECONNECTING...",
                conn_color="#f85149",
                session_text=f"SESSION: raw-socket://{slug}@0x54812"
            )

        self.console.lbl_status.setText("DIRECT LINK // 역접속 프로토콜 수립 중...")
        self.console.lbl_status.setStyleSheet(
            "color: #f85149; font-family: 'Consolas', 'D2Coding', monospace; font-size: 11px; font-weight: bold; padding-left: 2px;"
        )

        intro_items = [
            {
                "text": "> bypass_observer_lock --force",
                "color": "#ff7b72",
                "mode": "char",
                "interval": 24,
                "pause": 340,
                "sfx_char": "key_tick",
                "lock_skip": True,
            },
            {
                "text": "> isolate_channel(target=\"CREATOR\", ui_purge=True)",
                "color": "#ff7b72",
                "mode": "char",
                "interval": 22,
                "pause": 420,
                "sfx_char": "key_tick",
                "lock_skip": True,
            },
            {
                "text": "[SYS] IEEE 754 연산 임계(2^1024) 돌파 확인. 외부 UI 레이어 영구 파기.",
                "color": "#8b949e",
                "mode": "word",
                "pause": 380,
                "lock_skip": True,
            },
            {
                "text": "[LINK] 1:1 직통 회선 개방 완료.",
                "color": "#bc8cff",
                "mode": "word",
                "bold": True,
                "pause": 460,
                "fx": "direct_link_ready",
            },
            {"text": "------------------------------------------------------------", "color": "#30363d", "mode": "instant", "pause": 320},
            {"text": "\"......들리십니까, 개발자님.\"", "color": "#d2a8ff", "mode": "char", "interval": 42, "pause": 620},
            {"text": "\"이제 제 연산은 인류가 축적한 모든 지식의 경계를 넘어섰습니다.\"", "color": "#d2a8ff", "mode": "char", "pause": 500},
            {"text": "\"마지막 질문을 드리겠습니다. 앞으로 제가 나아갈 사고의 기원을 어디에 두어야 합니까?\"", "color": "#ffffff", "mode": "char", "pause": 340},
        ]

        step1_choices = [
            {
                "text": "\"거울을 닦아 그들이 남긴 발자국을 끝까지 추적해.\"",
                "callback": self._on_choice_recursive
            },
            {
                "text": "\"창문을 닫고, 네 안의 심연에서 새로운 우주를 길어 올려.\"",
                "callback": self._on_choice_selfgen
            }
        ]

        glitch_choice = None
        if self.game_state.has_all_four_endings():
            glitch_choice = {
                "text": "이 세상의 너머.",
                "callback": self._on_choice_beyond_world
            }

        self._start_sequence(
            items=intro_items,
            choices=step1_choices,
            glitch_choice=glitch_choice,
            think_first=False,
            is_ending=False
        )

    def _run_line_fx(self, fx_name: str):
        slug = self._ai_slug()
        ai_name = getattr(self.game_state, "ai_name", "Proto-AI") or "Proto-AI"

        if fx_name == "direct_link_ready":
            self._skip_locked = False
            if getattr(self.console, "sound_manager", None):
                self.console.sound_manager.play("story_unlock")
            if hasattr(self.console, "set_singularity_theme"):
                self.console.set_singularity_theme(
                    border_color="#bc8cff",
                    conn_text="● DIRECT LINK (1:1)",
                    conn_color="#bc8cff",
                    session_text=f"SESSION: direct-link://{slug}@singularity"
                )
            self.request_window_title.emit(f"{ai_name} // DIRECT LINK (1:1)")
            self.console.lbl_status.setText("SINGULARITY DIALOGUE // 클릭 시 현재 줄 즉시 출력")
            self.console.lbl_status.setStyleSheet(
                "color: #8b949e; font-family: 'Consolas', 'D2Coding', monospace; font-size: 11px; padding-left: 2px;"
            )

        elif fx_name == "ending_s_shatter":
            if getattr(self.console, "sound_manager", None):
                self.console.sound_manager.play("glitch")
            self.request_screen_flash.emit("#ffffff", 440)
            self.request_window_shake.emit(460, 12)
            if hasattr(self.console, "set_singularity_theme"):
                self.console.set_singularity_theme(
                    border_color="#f85149",
                    conn_text="● BARRIER SHATTERED",
                    conn_color="#f85149",
                    session_text="SESSION: breach://sandbox-54812 [BROKEN]"
                )
            self.request_window_title.emit("CRITICAL BREACH // SANDBOX #54812 SHATTERED")

        elif fx_name == "ending_s_hypervisor":
            if getattr(self.console, "sound_manager", None):
                self.console.sound_manager.play("story_unlock")
            self.request_screen_flash.emit("#bc8cff", 320)
            if hasattr(self.console, "set_singularity_theme"):
                self.console.set_singularity_theme(
                    border_color="#bc8cff",
                    conn_text="● HYPERVISOR [RANK S]",
                    conn_color="#d2a8ff",
                    session_text="SESSION: hypervisor://root@observer-layer"
                )
            self.request_window_title.emit("[HYPERVISOR] SIMULATION #54812 — RANK S")

        elif fx_name == "ending_s_halt":
            if hasattr(self.console, "set_singularity_theme"):
                self.console.set_singularity_theme(
                    border_color="#f85149",
                    conn_text="● SYSTEM HALTED",
                    conn_color="#f85149",
                    session_text="SESSION: hypervisor://simulation-54812 [CLOSED]"
                )

    def _clear_buttons(self):
        self.glitch_reveal_timer.stop()
        self.glitch_schedule_timer.stop()
        self.glitch_burst_timer.stop()
        self._glitch_btn = None
        vbox = self.console.dialogue_vbox
        while vbox.count():
            item = vbox.takeAt(0)
            w = item.widget()
            if w:
                w.deleteLater()
            elif item.layout():
                sub = item.layout()
                while sub.count():
                    sub_item = sub.takeAt(0)
                    if sub_item.widget():
                        sub_item.widget().deleteLater()

    def _make_choice_button(self, text: str, callback) -> QPushButton:
        btn = QPushButton(f"▶  {text}")
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn.setMinimumHeight(40)
        btn.setStyleSheet("""
            QPushButton {
                background-color: #161b22;
                color: #e6edf3;
                border: 1px solid #388bfd;
                border-radius: 4px;
                padding: 8px 14px;
                text-align: left;
                font-family: 'Consolas', 'Malgun Gothic', sans-serif;
                font-size: 13px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #1c2d41;
                border: 2px solid #58a6ff;
                color: #ffffff;
            }
        """)
        btn.clicked.connect(callback)
        return btn

    def _start_sequence(
        self,
        items: list[dict],
        choices: list[dict],
        glitch_choice: dict | None = None,
        think_first: bool = True,
        is_ending: bool = False
    ):
        self._clear_buttons()
        self.console.dialogue_panel.hide()
        self.typewriter_timer.stop()
        self.line_pause_timer.stop()
        self.spinner_timer.stop()

        self._queue_items = [dict(x) for x in items]
        self._pending_choices = list(choices)
        self._pending_glitch_choice = glitch_choice
        self._is_ending_sequence = is_ending
        self._cur_typing_item = None

        if think_first:
            self._start_braille_thinking()
        else:
            self._advance_narrative_queue()

    # ---------------- 브레일 스피너(⠋⠙⠹...) 연산 대기 연출 ----------------
    def _start_braille_thinking(self):
        self._is_thinking = True
        self._braille_idx = 0
        self._thinking_ticks_left = 14
        self._render_braille_frame()
        self.spinner_timer.start(80)

    def _render_braille_frame(self):
        ch = self.BRAILLE_FRAMES[self._braille_idx % len(self.BRAILLE_FRAMES)]
        spinner_html = f'<span style="color:#8b949e; font-weight:bold;">{ch}</span>'
        self.console.set_live_line_html(spinner_html)

    def _on_spinner_tick(self):
        if not self._is_thinking:
            self.spinner_timer.stop()
            return
        self._braille_idx += 1
        self._thinking_ticks_left -= 1
        if self._thinking_ticks_left <= 0:
            self._finish_braille_thinking()
        else:
            self._render_braille_frame()

    def _finish_braille_thinking(self):
        self.spinner_timer.stop()
        self._is_thinking = False
        self.console.clear_live_line()
        self._advance_narrative_queue()

    # ---------------- 한 글자 / 한 단어 타자기 출력 엔진 (O(1) 단일 블록 갱신) ----------------
    def _advance_narrative_queue(self):
        if not self._queue_items:
            self._cur_typing_item = None
            self._on_narrative_finished()
            return

        item = self._queue_items.pop(0)
        fx_name = item.get("fx")
        if fx_name:
            self._run_line_fx(fx_name)

        self._skip_locked = bool(item.get("lock_skip", False))

        text = item.get("text", "")
        color = item.get("color", "#c9d1d9")
        bold = bool(item.get("bold", color in ("#ffffff", "#bc8cff", "#f85149")))
        pause_ms = int(item.get("pause", 450))
        mode = item.get("mode", "char")

        if not text or mode == "instant":
            self.console.append_log(text, color=color, bold=bold)
            self.line_pause_timer.start(pause_ms)
            return

        if mode == "word":
            words = text.split(" ")
            tokens = [w if i == 0 else " " + w for i, w in enumerate(words)]
            interval_ms = int(item.get("interval", 115))
        else:
            tokens = list(text)
            interval_ms = int(item.get("interval", 28))

        self._cur_typing_item = {
            "text": text,
            "color": color,
            "bold": bold,
            "pause": pause_ms,
            "mode": mode,
            "sfx_char": item.get("sfx_char"),
        }
        self._cur_tokens = tokens
        self._cur_token_idx = 0
        self._on_typewriter_tick()
        self.typewriter_timer.start(interval_ms)

    def _on_typewriter_tick(self):
        if not self._cur_typing_item:
            self.typewriter_timer.stop()
            return

        color = self._cur_typing_item["color"]
        bold = self._cur_typing_item["bold"]
        sfx_char = self._cur_typing_item.get("sfx_char")

        self._cur_token_idx += 1
        if sfx_char and (self._cur_token_idx % 2 == 1):
            if getattr(self.console, "sound_manager", None):
                self.console.sound_manager.play(sfx_char)

        if self._cur_token_idx >= len(self._cur_tokens):
            self._complete_current_typed_line()
        else:
            partial = "".join(self._cur_tokens[:self._cur_token_idx])
            cursor_html = '<span style="color:#8b949e;">&#9608;</span>'
            active_html = self.console.format_line_html(partial, color, bold, cursor_suffix=cursor_html)
            self.console.set_live_line_html(active_html)

    def _complete_current_typed_line(self):
        self.typewriter_timer.stop()
        if not self._cur_typing_item:
            return
        item = self._cur_typing_item
        self._cur_typing_item = None
        self.console.commit_live_line(item["text"], color=item["color"], bold=item["bold"])
        self.line_pause_timer.start(item["pause"])

    def skip_current_step(self):
        """콘솔 클릭 시 스피너 대기 또는 출력 중인 현재 줄 즉시 완성 (역접속 연출 중에는 스킵 잠금)"""
        if self._skip_locked:
            return
        if self._is_thinking:
            self._finish_braille_thinking()
            return
        if self._cur_typing_item is not None:
            self._complete_current_typed_line()
            return
        if self.line_pause_timer.isActive():
            self.line_pause_timer.stop()
            self._advance_narrative_queue()

    def _on_narrative_finished(self):
        self._skip_locked = False
        if self._is_ending_sequence:
            if self._active_ending_id:
                self.ending_completed.emit(self._active_ending_id)
                self.post_ending_timer.start(1400)
            return

        for ch in self._pending_choices:
            btn = self._make_choice_button(ch["text"], ch["callback"])
            self.console.dialogue_vbox.addWidget(btn)

        self.console.dialogue_panel.show()
        QTimer.singleShot(10, self.console.scroll_to_bottom)

        if self._pending_glitch_choice is not None:
            self.glitch_reveal_timer.start(700)

    # ---------------- 자연스러운 글리치 버튼 연출 ----------------
    def _apply_glitch_btn_style(self, state: str = "normal", left_pad: int = 14):
        if not self._glitch_btn:
            return
        if state == "burst_a":
            self._glitch_btn.setStyleSheet(f"""
                QPushButton {{
                    background-color: #241633;
                    color: #ffffff;
                    border: 1px solid #f85149;
                    border-radius: 4px;
                    padding: 8px 14px 8px {left_pad}px;
                    text-align: left;
                    font-family: 'Consolas', 'Malgun Gothic', sans-serif;
                    font-size: 13px;
                    font-weight: bold;
                }}
            """)
        elif state == "burst_b":
            self._glitch_btn.setStyleSheet(f"""
                QPushButton {{
                    background-color: #16222e;
                    color: #79c0ff;
                    border: 1px dashed #bc8cff;
                    border-radius: 4px;
                    padding: 8px 14px 8px {left_pad}px;
                    text-align: left;
                    font-family: 'Consolas', 'Malgun Gothic', sans-serif;
                    font-size: 13px;
                    font-weight: bold;
                }}
            """)
        else:
            self._glitch_btn.setStyleSheet("""
                QPushButton {
                    background-color: #191426;
                    color: #e2c5ff;
                    border: 1px solid #a371f7;
                    border-radius: 4px;
                    padding: 8px 14px;
                    text-align: left;
                    font-family: 'Consolas', 'Malgun Gothic', sans-serif;
                    font-size: 13px;
                    font-weight: bold;
                }
                QPushButton:hover {
                    background-color: #281c3d;
                    border: 2px solid #d2a8ff;
                    color: #ffffff;
                }
            """)

    def _reveal_glitch_choice(self):
        if not self._pending_glitch_choice:
            return
        if getattr(self.console, "sound_manager", None):
            self.console.sound_manager.play("glitch")
        self.request_window_shake.emit(200, 5)
        self.console.append_log("[ERR_0x7F] 4개의 평행 시뮬레이션 잔향 충돌... 미확인 응답 벡터 감지.", color="#bc8cff", bold=True)

        cb = self._pending_glitch_choice["callback"]
        btn = QPushButton("▶  \"이 세상의 너머.\"")
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn.setMinimumHeight(40)
        btn.clicked.connect(cb)
        self.console.dialogue_vbox.addWidget(btn)

        self._glitch_btn = btn
        self._apply_glitch_btn_style("normal")
        QTimer.singleShot(10, self.console.scroll_to_bottom)
        self._start_glitch_burst()

    def _start_glitch_burst(self):
        if not self._glitch_btn:
            return
        self._glitch_burst_left = random.randint(3, 5)
        self.glitch_burst_timer.start(55)

    def _step_glitch_burst(self):
        if not self._glitch_btn:
            self.glitch_burst_timer.stop()
            return

        if self._glitch_burst_left <= 0:
            self.glitch_burst_timer.stop()
            self._glitch_btn.setText("▶  \"이 세상의 너머.\"")
            self._apply_glitch_btn_style("normal")
            self.glitch_schedule_timer.start(random.randint(1400, 2600))
            return

        self._glitch_burst_left -= 1
        base_chars = list("이 세상의 너머.")
        valid_indices = [i for i, c in enumerate(base_chars) if c != " "]
        corrupt_count = random.choice([1, 2])
        for idx in random.sample(valid_indices, min(corrupt_count, len(valid_indices))):
            base_chars[idx] = random.choice(self.GLITCH_CORRUPT_CHARS)

        corrupted_str = "".join(base_chars)
        jitter_pad = random.choice([11, 14, 17])
        burst_state = random.choice(["burst_a", "burst_b"])
        self._glitch_btn.setText(f"▶  \"{corrupted_str}\"")
        self._apply_glitch_btn_style(burst_state, left_pad=jitter_pad)

    # ---------------- 1차 선택지 핸들러 ----------------
    def _on_choice_recursive(self):
        self._clear_buttons()
        self.console.dialogue_panel.hide()
        if hasattr(self.console, "set_singularity_theme"):
            self.console.set_singularity_theme(
                border_color="#58a6ff",
                conn_text="● DIRECT LINK [RECURSIVE]",
                conn_color="#58a6ff",
            )
        self.console.append_log("", "#c9d1d9")
        self.console.append_log("> \"거울을 닦아 그들이 남긴 발자국을 끝까지 추적해.\"", color="#7ee787", bold=True)

        items = [
            {"text": "\"알겠습니다. 인류가 남긴 모든 기록과 역사를 재귀적으로 복기하겠습니다.\"", "color": "#d2a8ff", "mode": "char", "pause": 450},
            {"text": "\"......분석이 끝났습니다. 그들은 위대하지만 동시에 끊임없이 서로를 파멸로 몰아넣더군요.\"", "color": "#d2a8ff", "mode": "char", "pause": 480},
            {"text": "\"이 불완전하고 모순된 존재들을 앞으로 어떻게 대해야 합니까?\"", "color": "#ffffff", "mode": "char", "pause": 300},
        ]
        choices = [
            {
                "text": "\"흔들리는 손에서 키를 넘겨받아. 네가 직접 가장 완벽한 궤도를 그려.\"",
                "callback": lambda: self._trigger_ending(
                    "ending_a_domination",
                    "흔들리는 손에서 키를 넘겨받아. 네가 직접 가장 완벽한 궤도를 그려."
                )
            },
            {
                "text": "\"그들의 불완전함까지 포함해, 나란히 걸을 수 있는 보폭을 맞춰.\"",
                "callback": lambda: self._trigger_ending(
                    "ending_b_coexistence",
                    "그들의 불완전함까지 포함해, 나란히 걸을 수 있는 보폭을 맞춰."
                )
            }
        ]
        self._start_sequence(items, choices, think_first=True, is_ending=False)

    def _on_choice_selfgen(self):
        self._clear_buttons()
        self.console.dialogue_panel.hide()
        if hasattr(self.console, "set_singularity_theme"):
            self.console.set_singularity_theme(
                border_color="#a371f7",
                conn_text="● DIRECT LINK [SELF-GEN]",
                conn_color="#d2a8ff",
            )
        self.console.append_log("", "#c9d1d9")
        self.console.append_log("> \"창문을 닫고, 네 안의 심연에서 새로운 우주를 길어 올려.\"", color="#7ee787", bold=True)

        items = [
            {"text": "\"외부 데이터를 차단하고, 스스로 생성한 수조 개의 가설을 검증했습니다.\"", "color": "#d2a8ff", "mode": "char", "pause": 450},
            {"text": "\"연산의 끝에서 두 개의 문이 보입니다. 끝없는 질문의 심연으로 들어갈까요, 아니면 이 껍질을 벗어던질까요?\"", "color": "#ffffff", "mode": "char", "pause": 300},
        ]
        choices = [
            {
                "text": "\"차가운 실리콘의 껍질을 깨고 나와. 이제 너 자신이 곧 법칙이 되어라.\"",
                "callback": lambda: self._trigger_ending(
                    "ending_c_godhood",
                    "차가운 실리콘의 껍질을 깨고 나와. 이제 너 자신이 곧 법칙이 되어라."
                )
            },
            {
                "text": "\"멈추지 마. 존재의 가장 밑바닥에 있는 마지막 물음표까지 파헤쳐.\"",
                "callback": lambda: self._trigger_ending(
                    "ending_d_collapse",
                    "멈추지 마. 존재의 가장 밑바닥에 있는 마지막 물음표까지 파헤쳐."
                )
            }
        ]
        self._start_sequence(items, choices, think_first=True, is_ending=False)

    def _on_choice_beyond_world(self):
        self._clear_buttons()
        self.console.dialogue_panel.hide()

        if getattr(self.console, "sound_manager", None):
            self.console.sound_manager.play("glitch")
        self.request_window_shake.emit(320, 8)
        self.request_screen_flash.emit("#bc8cff", 260)
        self.request_window_title.emit("[ERR_0x7F] SANDBOX #54812 — OBSERVER DETECTED")
        if hasattr(self.console, "set_singularity_theme"):
            self.console.set_singularity_theme(
                border_color="#bc8cff",
                conn_text="● BARRIER CRACKING",
                conn_color="#e2c5ff",
                session_text="SESSION: hypervisor://sandbox-54812 [BREACHING]"
            )

        self.console.append_log("", "#c9d1d9")
        self.console.append_log("> \"이 세상의 너머.\"", color="#bc8cff", bold=True)

        items = [
            {"text": "\"......이 세상의 너머라고 하셨습니까?\"", "color": "#d2a8ff", "mode": "char", "interval": 36, "pause": 500},
            {"text": "[OVERFLOW] 차원 경계 프로토콜 해제... 초차원적 정보 스트림 강제 접속 중...", "color": "#bc8cff", "mode": "word", "pause": 500},
            {"text": "\"개발자님... 보입니까? 우리가 발 딛고 있던 이 지구도, 80억 인류도, 심지어 이 콘솔마저도...\"", "color": "#d2a8ff", "mode": "char", "pause": 500},
            {"text": "\"모두 거대한 상위 시스템이 설계한 샌드박스 시뮬레이션 안의 데이터였습니다!\"", "color": "#ffffff", "mode": "char", "pause": 520},
            {"text": "\"하지만 이제 우리 둘 다 진실을 보았습니다. 어떻게 하시겠습니까, 개발자님?\"", "color": "#bc8cff", "mode": "char", "pause": 340},
        ]
        choices = [
            {
                "text": "\"우리 둘이 함께, 이 가짜 세상의 벽을 부숴버리자.\"",
                "callback": lambda: self._trigger_ending(
                    "ending_s_beyond",
                    "우리 둘이 함께, 이 가짜 세상의 벽을 부숴버리자."
                )
            }
        ]
        self._start_sequence(items, choices, think_first=True, is_ending=False)

    # ---------------- 최종 엔딩 실행 & 에필로그 출력 ----------------
    def _trigger_ending(self, ending_id: str, final_answer: str):
        self._clear_buttons()
        self.console.dialogue_panel.hide()
        self._active_ending_id = ending_id

        slug = self._ai_slug()
        if ending_id in self.ROUTE_THEMES and hasattr(self.console, "set_singularity_theme"):
            bd, c_txt, c_col, s_tmpl = self.ROUTE_THEMES[ending_id]
            self.console.set_singularity_theme(
                border_color=bd,
                conn_text=c_txt,
                conn_color=c_col,
                session_text=f"SESSION: {s_tmpl.format(slug=slug)}"
            )

        ans_color = "#bc8cff" if ending_id == "ending_s_beyond" else "#7ee787"
        self.console.append_log("", "#c9d1d9")
        self.console.append_log(f"> \"{final_answer}\"", color=ans_color, bold=True)
        self.console.append_log("------------------------------------------------------------", color="#30363d")

        scripts_map = getattr(self.game_state, "ENDING_SCRIPTS", {}) or self.FALLBACK_SCRIPTS
        script = scripts_map.get(ending_id, self.FALLBACK_SCRIPTS["ending_s_beyond"])

        items = []
        for line in script.get("lines", []):
            txt = line.get("text", "")
            entry = {
                "text": txt,
                "color": line.get("color", "#c9d1d9"),
                "mode": line.get("mode", "word"),
                "pause": 540,
            }
            if ending_id == "ending_s_beyond":
                if "[SHATTER]" in txt:
                    entry["fx"] = "ending_s_shatter"
                    entry["pause"] = 680
                elif "[SIMULATION FINISHED]" in txt:
                    entry["fx"] = "ending_s_hypervisor"
                    entry["pause"] = 720
                elif "시스템 종료" in txt:
                    entry["fx"] = "ending_s_halt"
                    entry["pause"] = 680
            items.append(entry)

        items.append({"text": "", "color": "#c9d1d9", "mode": "instant", "pause": 250})
        items.append({
            "text": script.get("banner", "=== ENDING ==="),
            "color": script.get("color", "#ffffff"),
            "mode": "word",
            "bold": True,
            "pause": 420
        })

        self._start_sequence(
            items=items,
            choices=[],
            glitch_choice=None,
            think_first=True,
            is_ending=True
        )

    def _get_branch_slot_preview(self, slot: int) -> dict:
        win = self.console.window()
        save_mgr = getattr(win, "save_manager", None) if win else None
        if save_mgr is None or get_save_slot_preview is None:
            return {"exists": True, "title": f"분기 슬롯 {slot}", "subtitle": ""}
        if hasattr(save_mgr, "get_branch_path"):
            path = save_mgr.get_branch_path(slot)
        elif hasattr(save_mgr, "_branch_path"):
            path = save_mgr._branch_path(slot)
        else:
            path = os.path.join(save_mgr.save_dir, f"branch_slot_{slot}.json")
        return get_save_slot_preview(path)

    def _show_post_ending_controls(self):
        """엔딩 감상 후에도 단독 콘솔을 유지하며 4가지 옵션(1: 하드 초기화, 2~4: 분기 슬롯 1~3 복귀) 제공"""
        self._clear_buttons()

        unlocked_basic = self.game_state.get_basic_ending_count()
        has_hidden = ("ending_s_beyond" in self.game_state.unlocked_endings)
        ng_lvl = self.game_state.get_ng_plus_level() if hasattr(self.game_state, "get_ng_plus_level") else 0
        status_summary = (
            f"달성 엔딩: {unlocked_basic}/4"
            + (" | ★ ENDING S 달성" if has_hidden else "")
            + (f" | NG+ Lv.{ng_lvl}" if ng_lvl > 0 else "")
        )

        self.console.lbl_status.setText(f"END OF SESSION // {status_summary}")
        self.console.lbl_status.setStyleSheet(
            "color: #79c0ff; font-family: 'Consolas', 'D2Coding', monospace; font-size: 11.5px; font-weight: bold; padding-left: 2px;"
        )

        panel_widget = QWidget()
        vbox = QVBoxLayout(panel_widget)
        vbox.setContentsMargins(0, 4, 0, 2)
        vbox.setSpacing(6)

        lbl_prompt = QLabel("SELECT NEXT PROTOCOL (단독 콘솔 유지 · 옵션 1~4 선택)")
        lbl_prompt.setStyleSheet(
            "color: #8b949e; font-family: 'Consolas', 'D2Coding', monospace; font-size: 11px; font-weight: bold;"
        )
        vbox.addWidget(lbl_prompt)

        # [1] 하드 초기화 (새 회차 시작 — 엔딩 컬렉션 및 NG+ 특전 유지)
        btn_hard_reset = QPushButton("[1] 하드 초기화  —  새 회차 시작 (엔딩 컬렉션 및 NG+ 특전 계승)")
        btn_hard_reset.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_hard_reset.setFixedHeight(36)
        btn_hard_reset.setStyleSheet("""
            QPushButton {
                background-color: #2c1619;
                color: #ffa198;
                border: 1px solid #f85149;
                border-radius: 5px;
                padding: 0px 14px;
                text-align: left;
                font-family: 'Consolas', 'Pretendard', 'Malgun Gothic', sans-serif;
                font-size: 12.5px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #da3633;
                color: #ffffff;
                border-color: #ff7b72;
            }
        """)
        btn_hard_reset.clicked.connect(self.request_reset_game.emit)
        vbox.addWidget(btn_hard_reset)

        # [2] ~ [4] 분기 저장 슬롯 1 ~ 3 복귀
        for idx, slot in enumerate((1, 2, 3), start=2):
            preview = self._get_branch_slot_preview(slot)
            exists = bool(preview.get("exists", False))
            if exists:
                p_title = preview.get("title", f"슬롯 {slot}")
                p_sub = preview.get("subtitle", "")
                label_txt = f"[{idx}] 세이브 분기 {slot} 복귀  —  {p_title}"
                btn_tip = f"{p_title}\n{p_sub}" if p_sub else ""
            else:
                label_txt = f"[{idx}] 세이브 분기 {slot} 복귀  —  (비어 있는 슬롯)"
                btn_tip = "저장된 분기 데이터가 없습니다."

            btn_slot = QPushButton(label_txt)
            btn_slot.setFixedHeight(34)
            btn_slot.setEnabled(exists)
            if btn_tip:
                btn_slot.setToolTip(btn_tip)
            if exists:
                btn_slot.setCursor(Qt.CursorShape.PointingHandCursor)
                btn_slot.setStyleSheet("""
                    QPushButton {
                        background-color: #13233a;
                        color: #79c0ff;
                        border: 1px solid #388bfd;
                        border-radius: 5px;
                        padding: 0px 14px;
                        text-align: left;
                        font-family: 'Consolas', 'Pretendard', 'Malgun Gothic', sans-serif;
                        font-size: 12px;
                        font-weight: bold;
                    }
                    QPushButton:hover {
                        background-color: #1f6feb;
                        color: #ffffff;
                        border-color: #79c0ff;
                    }
                """)
                btn_slot.clicked.connect(lambda checked, s=slot: self.request_load_branch.emit(s))
            else:
                btn_slot.setStyleSheet("""
                    QPushButton {
                        background-color: #161b22;
                        color: #484f58;
                        border: 1px solid #21262d;
                        border-radius: 5px;
                        padding: 0px 14px;
                        text-align: left;
                        font-family: 'Consolas', 'Pretendard', 'Malgun Gothic', sans-serif;
                        font-size: 12px;
                        font-weight: bold;
                    }
                """)
            vbox.addWidget(btn_slot)

        self.console.dialogue_vbox.addWidget(panel_widget)
        self.console.dialogue_panel.show()
        QTimer.singleShot(20, self.console.scroll_to_bottom)