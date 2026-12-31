import os, sys
sys.path.insert(0,"/home/hatch/workspace/nova-v2/nova-clean")
from PyQt6.QtCore import Qt, QTimer, QSize
from PyQt6.QtGui import QIcon, QCursor, QPainter, QLinearGradient, QColor, QFont
from PyQt6.QtWidgets import (QApplication, QWidget, QPushButton,
                             QVBoxLayout, QHBoxLayout, QLabel,
                             QTextEdit, QFrame)
from PyQt6.QtTest import QTest
from nova.gui.nova_sky import NovaSkyOverlay

app=QApplication(sys.argv)

class Desktop(QWidget):
    def paintEvent(self,e):
        p=QPainter(self); g=QLinearGradient(0,0,self.width(),self.height())
        g.setColorAt(0,QColor("#0B2A4A")); g.setColorAt(.55,QColor("#123E63")); g.setColorAt(1,QColor("#0A1E38"))
        p.fillRect(self.rect(),g)
        # taskbar
        p.setPen(Qt.PenStyle.NoPen); p.setBrush(QColor(6,14,26,235))
        p.drawRect(0,self.height()-52,self.width(),52)
        for i,c in enumerate(("#22D3EE","#F59E0B","#2FBF71","#818CF8","#F472B6")):
            p.setBrush(QColor(c)); p.drawRoundedRect(self.width()//2-130+i*56,self.height()-42,34,34,9,9)
        p.end()
desk=Desktop(); desk.setWindowFlags(Qt.WindowType.FramelessWindowHint)
desk.setGeometry(0,0,1600,900); desk.show()

# Real text-editor app window with the client note
editor=QWidget(); editor.setWindowTitle("sky_note.txt — Text Editor")
editor.setGeometry(110,120,930,660)
editor.setStyleSheet("background:#F8FAFC;")
el=QVBoxLayout(editor); el.setContentsMargins(0,0,0,0); el.setSpacing(0)
bar=QFrame(); bar.setFixedHeight(46); bar.setStyleSheet("background:#E2E8F0;")
bl=QHBoxLayout(bar); bl.setContentsMargins(16,0,16,0)
dots=QLabel("● ● ●"); dots.setStyleSheet("color:#F87171;font-size:13px;background:transparent;")
title=QLabel("sky_note.txt — Text Editor"); title.setStyleSheet("color:#334155;font-size:14px;background:transparent;")
bl.addWidget(dots); bl.addSpacing(14); bl.addWidget(title); bl.addStretch()
text=QTextEdit(); text.setPlainText(open("/tmp/sky_note.txt").read())
text.setStyleSheet("background:#FFFFFF;color:#0B1E30;border:none;padding:34px 44px;font-size:19px;")
el.addWidget(bar); el.addWidget(text)
editor.show(); editor.raise_()

# Mini Nova dashboard window
dash=QWidget(); dash.setWindowTitle("Nova")
dash.resize(340,200); dash.move(1180,600)
dash.setStyleSheet("background:#050508;")
lay=QVBoxLayout(dash); lay.setContentsMargins(22,18,22,18); lay.setSpacing(12)
t=QLabel("NOVA"); t.setStyleSheet("color:#fff;font-size:22px;font-weight:800;background:transparent;")
s=QLabel("System ready — bolo kya karna hai"); s.setStyleSheet("color:#A5B4C4;font-size:13px;background:transparent;")
btn=QPushButton("Nova Sky")
btn.setIcon(QIcon("/home/hatch/workspace/nova-v2/nova-clean/assets/nova-sky-logo-navy-tight.png"))
btn.setIconSize(QSize(18,18)); btn.setFixedHeight(36)
btn.setStyleSheet("color:#050508;background:#22D3EE;border:none;border-radius:999px;padding:6px 16px;font-weight:700;font-size:14px;")
lay.addWidget(t); lay.addWidget(s); lay.addWidget(btn); lay.addStretch()
dash.show(); dash.raise_()

sky=None
def type_into_editor():
    editor.raise_(); text.setFocus()
    cur=text.textCursor(); cur.movePosition(cur.MoveOperation.End); text.setTextCursor(cur)
    QTest.keyClick(text,Qt.Key.Key_Return); QTest.keyClicks(text,"Status: audit email tayyar hai.",delay=28)
def activate():
    global sky
    sky=NovaSkyOverlay(); sky.show(); sky.raise_(); sky.activateWindow()
    sky.set_state("listening")
    sky.add_bubble("user","Hey Nova, activate Sky")
    QTimer.singleShot(900, lambda: sky.add_bubble("nova","Nova Sky on hai. Bolo kya karna hai."))
    QTimer.singleShot(2600, working)
def working():
    sky.set_state("working","Working — note parh rahi hoon, email tayyar kar rahi hoon")
    sky.add_bubble("user","Perfect Coaching ko free audit email bhej do")
    sky._input.setText("Perfect Coaching ko free audit email bhej do")
    for i in range(27):
        x=320+(980-320)*i/26; y=300+(470-300)*i/26
        QTimer.singleShot(i*110, lambda x=x,y=y: sky.move_cursor(x,y,"Note parh rahi hoon"))
    QTimer.singleShot(3400, approval)
def approval():
    sky.hide_cursor()
    sky.add_bubble("nova","Email tayyar hai. Bhejne se pehle tumhari ijazat chahiye.")
    sky.show_approval("Send: Perfect Coaching Academy ko free audit email bhejna hai. Bhejun?",
                      callback=lambda ok: QTimer.singleShot(700, done))
    QTimer.singleShot(2600, click_approve)
def click_approve():
    b=sky._approve_btn; c=b.mapToGlobal(b.rect().center()); QCursor.setPos(c)
    QTimer.singleShot(650, lambda: QTest.mouseClick(b, Qt.MouseButton.LeftButton))
def done():
    sky.set_state("done","Done — email bhej diya")
    sky.add_bubble("nova","Done — free audit email bhej diya.")
    QTimer.singleShot(3000, close_sky)
def close_sky():
    sky.close_sky(); editor.raise_(); text.setFocus()
    cur=text.textCursor(); cur.movePosition(cur.MoveOperation.End); text.setTextCursor(cur)
    QTest.keyClick(text,Qt.Key.Key_Return); QTest.keyClicks(text,"Status: email bhej diya gaya.",delay=30)
    QTimer.singleShot(2600, app.quit)
btn.clicked.connect(activate)
def glide_click():
    c=btn.mapToGlobal(btn.rect().center())
    for i in range(21):
        x=int(800+(c.x()-800)*i/20); y=int(450+(c.y()-450)*i/20)
        QTimer.singleShot(i*70, lambda x=x,y=y: QCursor.setPos(x,y))
    QTimer.singleShot(1600, lambda: QTest.mouseClick(btn, Qt.MouseButton.LeftButton))
QTimer.singleShot(600, type_into_editor)
QTimer.singleShot(3400, glide_click)
QTimer.singleShot(40000, app.quit)
sys.exit(app.exec())
