"""
PyQt5 仿豆包风格聊天界面 - 支持流式输出 + 文件上传
"""
import sys
import os
from PyQt5.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QScrollArea, QLabel, QPushButton, QTextEdit, QFileDialog,
    QSizePolicy, QFrame, QSpacerItem
)
from PyQt5.QtCore import Qt, QThread, pyqtSignal, QTimer, QMimeData, QSize
from PyQt5.QtGui import QFont, QColor, QIcon, QTextCursor, QPixmap, QPainter, QPen

from scripts.skill_core import LocalSkill
from scripts.file_reader import read_file, SUPPORTED_EXTENSIONS


# ======================== 流式输出工作线程 ========================
class StreamWorker(QThread):
    """后台线程：调用大模型并逐 token 发射信号"""
    token_signal = pyqtSignal(str)
    done_signal = pyqtSignal(str)
    error_signal = pyqtSignal(str)

    def __init__(self, skill: LocalSkill, user_input: str, file_content: str = ""):
        super().__init__()
        self.skill = skill
        self.user_input = user_input
        self.file_content = file_content
        self.full_response = ""

    def run(self):
        try:
            def on_token(token):
                self.full_response += token
                self.token_signal.emit(token)

            self.skill.run(
                self.user_input,
                stream=True,
                token_callback=on_token,
                file_content=self.file_content,
            )
            self.done_signal.emit(self.full_response)
        except Exception as e:
            self.error_signal.emit(str(e))


# ======================== 消息气泡组件 ========================
class MessageBubble(QFrame):
    """单条消息气泡，自适应内容大小"""

    def __init__(self, text: str = "", is_user: bool = False, filename: str = "", parent_width: int = 800):
        super().__init__()
        self.is_user = is_user
        self.parent_width = parent_width
        self._setup_ui(text, filename)

    def _setup_ui(self, text: str, filename: str):
        self.setFrameShape(QFrame.NoFrame)

        if self.is_user:
            bg_color = "#E3F2FD"
            text_color = "#1A1A1A"
            max_w = max(int(self.parent_width * 0.45), 200)
        else:
            bg_color = "#FFFFFF"
            text_color = "#1A1A1A"
            max_w = max(int(self.parent_width * 0.75), 300)

        self.setMaximumWidth(max_w)
        self.setStyleSheet(f"""
            MessageBubble {{
                background-color: {bg_color};
                border-radius: 12px;
                border: 1px solid {"transparent" if self.is_user else "#E0E0E0"};
            }}
        """)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 10, 14, 10)
        layout.setSpacing(4)

        # 附件标签
        if filename:
            file_label = QLabel(f"📎 {filename}")
            file_label.setFont(QFont("Microsoft YaHei", 9))
            file_label.setStyleSheet("color: #666666; background: transparent; border: none;")
            file_label.setWordWrap(True)
            layout.addWidget(file_label)

        # 文本标签
        self.text_label = QLabel(text)
        self.text_label.setFont(QFont("Microsoft YaHei", 11))
        self.text_label.setStyleSheet(f"color: {text_color}; background: transparent; border: none; line-height: 1.6;")
        self.text_label.setWordWrap(True)
        self.text_label.setTextFormat(Qt.PlainText)
        self.text_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        layout.addWidget(self.text_label)

        self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Minimum)

    def update_max_width(self, parent_width: int):
        """根据新的父容器宽度更新气泡最大宽度"""
        if self.is_user:
            max_w = max(int(parent_width * 0.45), 200)
        else:
            max_w = max(int(parent_width * 0.75), 300)
        self.setMaximumWidth(max_w)

    def append_text(self, token: str):
        """流式追加文本"""
        current = self.text_label.text()
        self.text_label.setText(current + token)

    def get_text(self) -> str:
        return self.text_label.text()


# ======================== 聊天消息行（含头像+气泡） ========================
class MessageRow(QWidget):
    """一行消息：头像 + 气泡，用户消息靠右，AI消息靠左"""

    def __init__(self, text: str = "", is_user: bool = False, filename: str = "", parent_width: int = 800):
        super().__init__()
        self.is_user = is_user
        self._setup_ui(text, filename, parent_width)

    def _setup_ui(self, text: str, filename: str, parent_width: int):
        layout = QHBoxLayout(self)
        layout.setContentsMargins(16, 4, 16, 4)
        layout.setSpacing(10)

        # 头像
        avatar = QLabel()
        avatar.setFixedSize(36, 36)
        avatar.setAlignment(Qt.AlignCenter)
        avatar.setFont(QFont("Microsoft YaHei", 14))
        avatar.setStyleSheet("""
            border-radius: 18px;
            color: white;
            font-weight: bold;
        """)

        # 气泡
        self.bubble = MessageBubble(text, self.is_user, filename, parent_width)

        if self.is_user:
            avatar.setText("👤")
            avatar.setStyleSheet(avatar.styleSheet() + "background-color: #42A5F5;border-radius:18px;")
            layout.addStretch()
            layout.addWidget(self.bubble, 0, Qt.AlignRight)
            layout.addWidget(avatar, 0, Qt.AlignTop)
        else:
            avatar.setText("🤖")
            avatar.setStyleSheet(avatar.styleSheet() + "background-color: #66BB6A;border-radius:18px;")
            layout.addWidget(avatar, 0, Qt.AlignTop)
            layout.addWidget(self.bubble, 0, Qt.AlignLeft)
            layout.addStretch()

        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Minimum)


# ======================== 主窗口 ========================
class ChatWindow(QMainWindow):
    """仿豆包风格的聊天主窗口"""

    def __init__(self):
        super().__init__()
        self.skill = None
        self.worker = None
        self.current_ai_row = None
        self.attached_files = []  # [{"path": str, "name": str, "content": str}, ...]

        self._init_skill()
        self._init_ui()

    def _init_skill(self):
        """初始化大模型技能"""
        try:
            self.skill = LocalSkill()
        except Exception as e:
            print(f"❌ 初始化失败: {e}")

    def _init_ui(self):
        self.setWindowTitle("城市作战想定生成器")
        self.setMinimumSize(900, 700)
        # 根据屏幕DPI缩放，确保物理尺寸为1000x800
        from PyQt5.QtWidgets import QApplication
        screen = QApplication.primaryScreen()
        scale = screen.logicalDotsPerInch() / 96.0 if screen else 1.0
        self.resize(int(1000 * scale), int(800 * scale))

        # 主容器
        central = QWidget()
        self.setCentralWidget(central)
        main_layout = QVBoxLayout(central)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        # ===== 顶部标题栏 =====
        title_bar = QFrame()
        title_bar.setFixedHeight(52)
        title_bar.setStyleSheet("""
            QFrame {
                background-color: #FFFFFF;
                border-bottom: 1px solid #E8E8E8;
            }
        """)
        title_layout = QHBoxLayout(title_bar)
        title_layout.setContentsMargins(20, 0, 20, 0)

        title_label = QLabel("🏙️ 城市作战想定生成器")
        title_label.setFont(QFont("Microsoft YaHei", 14, QFont.Bold))
        title_label.setStyleSheet("color: #1A1A1A; border: none;")
        title_layout.addWidget(title_label)

        # 清空按钮
        clear_btn = QPushButton("🗑 清空对话")
        clear_btn.setFont(QFont("Microsoft YaHei", 10))
        clear_btn.setCursor(Qt.PointingHandCursor)
        clear_btn.setStyleSheet("""
            QPushButton {
                background-color: transparent;
                color: #888888;
                border: 1px solid #DDDDDD;
                border-radius: 6px;
                padding: 5px 14px;
            }
            QPushButton:hover {
                background-color: #F5F5F5;
                color: #333333;
            }
        """)
        clear_btn.clicked.connect(self._on_clear)
        title_layout.addStretch()
        title_layout.addWidget(clear_btn)

        main_layout.addWidget(title_bar)

        # ===== 聊天消息滚动区域 =====
        self.scroll_area = QScrollArea()
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.scroll_area.setStyleSheet("""
            QScrollArea {
                background-color: #F5F5F5;
                border: none;
            }
            QScrollBar:vertical {
                width: 6px;
                background: transparent;
            }
            QScrollBar::handle:vertical {
                background: #C0C0C0;
                border-radius: 3px;
                min-height: 30px;
            }
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
                height: 0px;
            }
        """)

        self.chat_container = QWidget()
        self.chat_container.setStyleSheet("background-color: #F5F5F5;")
        self.chat_layout = QVBoxLayout(self.chat_container)
        self.chat_layout.setContentsMargins(0, 12, 0, 12)
        self.chat_layout.setSpacing(6)
        self.chat_layout.addStretch()

        self.scroll_area.setWidget(self.chat_container)
        main_layout.addWidget(self.scroll_area, 1)

        # ===== 附件预览栏（动态，每个文件一个标签+删除按钮） =====
        self.attach_bar = QFrame()
        self.attach_bar.setStyleSheet("""
            QFrame {
                background-color: #FAFAFA;
                border-top: 1px solid #E8E8E8;
            }
        """)
        self.attach_bar.setVisible(False)
        self.attach_bar_layout = QVBoxLayout(self.attach_bar)
        self.attach_bar_layout.setContentsMargins(16, 6, 16, 6)
        self.attach_bar_layout.setSpacing(4)
        # 文件标签容器（flow layout 用 QHBoxLayout 模拟换行）
        self.attach_tags_widget = QWidget()
        self.attach_tags_widget.setStyleSheet("background: transparent;")
        self.attach_tags_layout = QHBoxLayout(self.attach_tags_widget)
        self.attach_tags_layout.setContentsMargins(0, 0, 0, 0)
        self.attach_tags_layout.setSpacing(6)
        self.attach_tags_layout.addStretch()
        self.attach_bar_layout.addWidget(self.attach_tags_widget)

        main_layout.addWidget(self.attach_bar)

        # ===== 底部输入栏 =====
        input_bar = QFrame()
        input_bar.setStyleSheet("""
            QFrame {
                background-color: #FFFFFF;
                border-top: 1px solid #E8E8E8;
            }
        """)
        input_layout = QHBoxLayout(input_bar)
        input_layout.setContentsMargins(16, 10, 16, 14)
        input_layout.setSpacing(10)

        # 附件按钮（仿微信文件夹线图图标）
        self.attach_btn = QPushButton()
        self.attach_btn.setFixedSize(40, 40)
        self.attach_btn.setCursor(Qt.PointingHandCursor)
        self.attach_btn.setToolTip("上传文件（支持 PDF、Word、TXT）")
        self.attach_btn.setStyleSheet("""
            QPushButton {
                background-color: #F5F5F5;
                border: 1px solid #E0E0E0;
                border-radius: 8px;
                image: none;
            }
            QPushButton:hover {
                background-color: #E8E8E8;
            }
        """)
        self.attach_btn.clicked.connect(self._on_attach)
        # 用 QPainter 绘制文件夹线图图标
        pix = QPixmap(28, 28)
        pix.fill(QColor(0, 0, 0, 0))
        painter = QPainter(pix)
        pen = QPen(QColor("#666666"))
        pen.setWidth(2)
        painter.setPen(pen)
        painter.setBrush(Qt.NoBrush)
        # 文件夹形状：底部矩形 + 顶部小耳朵
        painter.drawRect(2, 9, 24, 16)  # 主体
        painter.drawLine(2, 9, 2, 6)    # 左竖线
        painter.drawLine(2, 6, 12, 6)   # 顶部横线
        painter.drawLine(12, 6, 14, 9)  # 斜线耳朵
        painter.end()
        self.attach_btn.setIcon(QIcon(pix))
        self.attach_btn.setIconSize(QSize(28, 28))
        input_layout.addWidget(self.attach_btn)

        # 输入框（自适应高度，最多9行，超出可滚动）
        self.input_edit = QTextEdit()
        self.input_edit.setFont(QFont("Microsoft YaHei", 11))
        self.input_edit.setPlaceholderText("输入消息，Enter 发送，Shift+Enter 换行...")
        self._input_line_height = 22
        self._input_min_height = 44
        self._input_max_height = self._input_line_height * 9 + 20  # 9行 + padding
        self.input_edit.setMinimumHeight(self._input_min_height)
        self.input_edit.setMaximumHeight(self._input_max_height)
        self.input_edit.setStyleSheet("""
            QTextEdit {
                background-color: #F5F5F5;
                border: 1px solid #E0E0E0;
                border-radius: 12px;
                padding: 8px 16px;
                color: #1A1A1A;
            }
            QTextEdit:focus {
                border: 1px solid #42A5F5;
            }
        """)
        self.input_edit.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.input_edit.setAcceptDrops(False)  # 禁止输入框拦截拖拽，由主窗口处理
        self.input_edit.document().contentsChanged.connect(self._adjust_input_height)
        self.input_edit.installEventFilter(self)
        input_layout.addWidget(self.input_edit, 1)

        # 发送按钮
        self.send_btn = QPushButton("➤")
        self.send_btn.setFixedSize(44, 44)
        self.send_btn.setFont(QFont("Microsoft YaHei", 18))
        self.send_btn.setCursor(Qt.PointingHandCursor)
        self.send_btn.setStyleSheet("""
            QPushButton {
                background-color: #1976D2;
                color: white;
                border: none;
                border-radius: 22px;
            }
            QPushButton:hover {
                background-color: #1565C0;
            }
            QPushButton:disabled {
                background-color: #BDBDBD;
            }
        """)
        self.send_btn.clicked.connect(self._on_send)
        input_layout.addWidget(self.send_btn)

        main_layout.addWidget(input_bar)

        # 全局样式
        self.setStyleSheet("""
            QMainWindow {
                background-color: #F5F5F5;
            }
        """)

        # 欢迎消息
        self._add_ai_message_row("你好！我是城市作战想定生成器 🏙️\n\n支持功能：\n• 输入问题，我会为你生成城市作战场景想定\n• 点击文件夹图标上传文件（PDF / Word / TXT），也可直接拖拽文件到窗口\n• 支持联网搜索实时信息")

        # 启用拖拽
        self.setAcceptDrops(True)

    # ============== 输入框自适应高度 ==============
    def _adjust_input_height(self):
        doc = self.input_edit.document()
        doc_height = int(doc.size().height()) + 16  # 加 padding
        new_height = max(self._input_min_height, min(doc_height, self._input_max_height))
        self.input_edit.setFixedHeight(new_height)

    # ============== 拖拽上传 ==============
    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            event.ignore()

    def dropEvent(self, event):
        for url in event.mimeData().urls():
            path = url.toLocalFile()
            ext = os.path.splitext(path)[1].lower()
            if ext in ['.pdf', '.docx', '.doc', '.txt']:
                if any(f["path"] == path for f in self.attached_files):
                    continue
                content = read_file(path)
                self.attached_files.append({"path": path, "name": os.path.basename(path), "content": content})
        self._update_attach_bar()

    # ============== 事件过滤器：Enter 发送 ==============
    def eventFilter(self, obj, event):
        if obj == self.input_edit and event.type() == event.KeyPress:
            from PyQt5.QtCore import QEvent
            key = event.key()
            modifiers = event.modifiers()
            if key in (Qt.Key_Return, Qt.Key_Enter) and not (modifiers & Qt.ShiftModifier):
                self._on_send()
                return True
        return super().eventFilter(obj, event)

    # ============== 滚动到底部 ==============
    def _scroll_to_bottom(self):
        QTimer.singleShot(50, lambda: self.scroll_area.verticalScrollBar().setValue(
            self.scroll_area.verticalScrollBar().maximum()
        ))

    # ============== 获取聊天区域可用宽度 ==============
    def _chat_width(self) -> int:
        return max(self.scroll_area.viewport().width(), 600)

    # ============== 添加用户消息行 ==============
    def _add_user_message_row(self, text: str, filename: str = ""):
        row = MessageRow(text, is_user=True, filename=filename, parent_width=self._chat_width())
        self.chat_layout.insertWidget(self.chat_layout.count() - 1, row)
        self._scroll_to_bottom()

    # ============== 添加 AI 消息行（返回行引用，用于流式追加） ==============
    def _add_ai_message_row(self, text: str = "") -> MessageRow:
        row = MessageRow(text, is_user=False, parent_width=self._chat_width())
        self.chat_layout.insertWidget(self.chat_layout.count() - 1, row)
        self._scroll_to_bottom()
        return row

    # ============== 附件操作 ==============
    def _on_attach(self):
        ext_filter = "支持的文件 (*.pdf *.docx *.doc *.txt);;PDF文件 (*.pdf);;Word文件 (*.docx *.doc);;文本文件 (*.txt)"
        paths, _ = QFileDialog.getOpenFileNames(self, "选择文件（可多选）", "", ext_filter)
        for path in paths:
            if any(f["path"] == path for f in self.attached_files):
                continue
            content = read_file(path)
            self.attached_files.append({"path": path, "name": os.path.basename(path), "content": content})
        self._update_attach_bar()

    def _remove_attachment(self, index=None):
        if index is not None and 0 <= index < len(self.attached_files):
            self.attached_files.pop(index)
        else:
            self.attached_files.clear()
        self._update_attach_bar()

    def _update_attach_bar(self):
        # 清空旧标签
        while self.attach_tags_layout.count() > 1:
            item = self.attach_tags_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        # 重建每个文件的标签
        for i, f in enumerate(self.attached_files):
            tag = QFrame()
            tag.setStyleSheet("""
                QFrame {
                    background-color: #E3F2FD;
                    border-radius: 10px;
                    border: 1px solid #BBDEFB;
                }
            """)
            tag_layout = QHBoxLayout(tag)
            tag_layout.setContentsMargins(8, 2, 4, 2)
            tag_layout.setSpacing(4)

            label = QLabel(f"📎 {f['name']}")
            label.setFont(QFont("Microsoft YaHei", 9))
            label.setStyleSheet("color: #1565C0; background: transparent; border: none;")
            tag_layout.addWidget(label)

            btn = QPushButton("✕")
            btn.setFixedSize(18, 18)
            btn.setCursor(Qt.PointingHandCursor)
            btn.setStyleSheet("""
                QPushButton {
                    background: transparent; color: #999; border: none; font-size: 12px;
                }
                QPushButton:hover { color: #FF5252; }
            """)
            idx = i
            btn.clicked.connect(lambda checked, x=idx: self._remove_attachment(x))
            tag_layout.addWidget(btn)

            self.attach_tags_layout.insertWidget(self.attach_tags_layout.count() - 1, tag)

        self.attach_bar.setVisible(len(self.attached_files) > 0)

    # ============== 发送消息 ==============
    def _on_send(self):
        text = self.input_edit.toPlainText().strip()
        if not text and not self.attached_files:
            return
        if self.worker and self.worker.isRunning():
            return

        if not self.skill:
            self._add_ai_message_row("❌ 大模型未初始化，请检查配置后重启程序")
            return

        # 清空输入框
        self.input_edit.clear()

        # 显示用户消息
        filenames = "、".join(f["name"] for f in self.attached_files) if self.attached_files else ""
        display_text = text if text else f"[上传文件: {filenames}]"
        self._add_user_message_row(display_text, filename=filenames)

        # 如果只有附件没有文字，默认提问
        if not text and self.attached_files:
            text = "请阅读我上传的文件内容并进行总结分析"

        # 合并所有附件内容
        file_content = ""
        if self.attached_files:
            parts = []
            for f in self.attached_files:
                parts.append(f"=== 文件：{f['name']} ===\n{f['content']}")
            file_content = "\n\n".join(parts)

        # 创建 AI 回复行（空气泡，等待流式填充）
        self.current_ai_row = self._add_ai_message_row("⏳ 正在思考...")

        # 禁用发送
        self.send_btn.setEnabled(False)
        self.attach_btn.setEnabled(False)

        # 清空附件
        self._remove_attachment()

        self.worker = StreamWorker(self.skill, text, file_content)
        self.worker.token_signal.connect(self._on_stream_token)
        self.worker.done_signal.connect(self._on_stream_done)
        self.worker.error_signal.connect(self._on_stream_error)
        self.worker.start()

    # ============== 流式 token 回调 ==============
    def _on_stream_token(self, token: str):
        if self.current_ai_row:
            bubble = self.current_ai_row.bubble
            if bubble.get_text() == "⏳ 正在思考...":
                bubble.text_label.setText("")
            bubble.append_text(token)
            self._scroll_to_bottom()

    def _on_stream_done(self, full_text: str):
        self.send_btn.setEnabled(True)
        self.attach_btn.setEnabled(True)
        self.current_ai_row = None
        self.worker = None
        self._scroll_to_bottom()

    def _on_stream_error(self, error: str):
        if self.current_ai_row:
            self.current_ai_row.bubble.text_label.setText(f"❌ 错误: {error}")
        self.send_btn.setEnabled(True)
        self.attach_btn.setEnabled(True)
        self.current_ai_row = None
        self.worker = None

    # ============== 窗口缩放时更新气泡宽度 ==============
    def resizeEvent(self, event):
        super().resizeEvent(event)
        new_width = self._chat_width()
        for i in range(self.chat_layout.count()):
            item = self.chat_layout.itemAt(i)
            widget = item.widget()
            if isinstance(widget, MessageRow):
                widget.bubble.update_max_width(new_width)

    # ============== 清空对话 ==============
    def _on_clear(self):
        if self.skill:
            self.skill.clear()
        # 清空聊天区域所有消息
        while self.chat_layout.count() > 1:
            item = self.chat_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        self._add_ai_message_row("✅ 对话已清空，请开始新的对话")


def launch_gui():
    """启动 GUI 应用"""
    app = QApplication(sys.argv)

    # 设置全局字体
    font = QFont("Microsoft YaHei", 10)
    app.setFont(font)

    window = ChatWindow()
    window.show()
    sys.exit(app.exec_())


if __name__ == "__main__":
    launch_gui()
