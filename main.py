import sys
import random
from pathlib import Path

from PySide6.QtWidgets import (
    QApplication,
    QLabel,
    QMenu,
    QSystemTrayIcon
)

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QPixmap, QTransform, QIcon

BASE_DIR = Path(__file__).resolve().parent
ASSETS = BASE_DIR / "assets" / "dog"


class DesktopDog(QLabel):

    def __init__(self):
        super().__init__()

        self.dogSize = 150
        self.speed = 2
        self.direction = 1
        self.state = "walking"

        self.paused = False
        self.frameIndex = 0

        # Load stationary poses
        self.sprites = {}

        for pose in ["standing", "sitting", "sleeping"]:
            self.sprites[pose] = self.loadSprite(
                ASSETS / f"{pose}.png"
            )

        # Load walking animation frames
        self.walkFrames = []

        for i in range(8):
            frame = self.loadSprite(
                ASSETS / "walk" / f"walk_{i:02}.png"
            )
            self.walkFrames.append(frame)

        # Window configuration
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint |
            Qt.WindowType.WindowStaysOnTopHint |
            Qt.WindowType.Tool
        )

        self.setAttribute(
            Qt.WidgetAttribute.WA_TranslucentBackground
        )

        self.setAlignment(
            Qt.AlignmentFlag.AlignHCenter |
            Qt.AlignmentFlag.AlignBottom
        )

        self.resize(self.dogSize, self.dogSize)

        self.screen = (
            QApplication.primaryScreen().availableGeometry()
        )

        self.move(
            self.screen.left() + 300,
            self.screen.bottom() - self.height() + 1
        )

        # Timer 1: Movement
        self.moveTimer = QTimer(self)
        self.moveTimer.timeout.connect(self.walk)
        self.moveTimer.start(30)

        # Timer 2: Walking animation
        self.animationTimer = QTimer(self)
        self.animationTimer.timeout.connect(self.animate)
        self.animationTimer.start(110)

        # Timer 3: Random behavior
        self.behaviorTimer = QTimer(self)
        self.behaviorTimer.timeout.connect(self.changeBehavior)
        self.behaviorTimer.start(8000)

        self.createTray()
        self.updateSprite()

    # -------------------------------
    # SPRITES AND ANIMATION
    # -------------------------------

    def loadSprite(self, path):
        pixmap = QPixmap(str(path))

        if pixmap.isNull():
            raise FileNotFoundError(
                f"Could not load sprite: {path}"
            )

        return pixmap.scaled(
            self.dogSize,
            self.dogSize,
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.FastTransformation
        )

    def updateSprite(self):

        if self.state == "walking":
            pixmap = self.walkFrames[self.frameIndex]
        else:
            pixmap = self.sprites[self.state]

        # Flip the image when walking left
        if self.direction == -1:
            pixmap = pixmap.transformed(
                QTransform().scale(-1, 1)
            )

        self.setPixmap(pixmap)

    def animate(self):
        if self.paused or self.state != "walking":
            return

        self.frameIndex = (
            self.frameIndex + 1
        ) % len(self.walkFrames)

        self.updateSprite()

    # -------------------------------
    # MOVEMENT AND BEHAVIOR
    # -------------------------------

    def walk(self):
        if self.paused or self.state != "walking":
            return

        newX = self.x() + self.speed * self.direction

        left = self.screen.left()
        right = self.screen.right() - self.width() + 1

        if newX >= right:
            self.direction = -1
            newX = right
            self.updateSprite()

        elif newX <= left:
            self.direction = 1
            newX = left
            self.updateSprite()

        self.move(newX, self.y())

    def changeBehavior(self):
        if self.paused:
            return

        self.state = random.choices(
            ["walking", "sitting", "sleeping", "standing"],
            weights=[65, 20, 10, 5]
        )[0]

        self.frameIndex = 0
        self.updateSprite()

    # -------------------------------
    # USER CONTROLS
    # -------------------------------

    def pauseDog(self):
        self.paused = True
        self.state = "sitting"
        self.updateSprite()
        self.show()

    def resumeDog(self):
        self.paused = False
        self.state = "walking"
        self.frameIndex = 0
        self.updateSprite()
        self.show()

    def sleepDog(self):
        self.paused = True
        self.state = "sleeping"
        self.updateSprite()
        self.show()

    def hideDog(self):
        self.paused = True
        self.hide()

    def showDog(self):
        self.paused = True
        self.state = "sitting"
        self.updateSprite()
        self.show()

    def toggleVisibility(self):
        if self.isVisible():
            self.hideDog()
        else:
            self.showDog()

    # -------------------------------
    # RIGHT-CLICK MENU
    # -------------------------------

    def createMenu(self, isTray=False):
        menu = QMenu()

        menu.addAction("Resume walking", self.resumeDog)
        menu.addAction("Stay here", self.pauseDog)
        menu.addAction("Go to sleep", self.sleepDog)

        menu.addSeparator()

        # Only show Hide if the tray is available
        if QSystemTrayIcon.isSystemTrayAvailable():
            menu.addAction("Movie mode / Hide", self.hideDog)

        # Show dog only belongs in the tray menu
        if isTray:
            menu.addAction("Show dog", self.showDog)

        menu.addSeparator()

        menu.addAction(
            "Exit",
            QApplication.instance().quit
        )

        return menu

    def contextMenuEvent(self, event):
        menu = self.createMenu()
        menu.exec(event.globalPos())

    # -------------------------------
    # SYSTEM TRAY
    # -------------------------------

    def createTray(self):

        self.tray = QSystemTrayIcon(self)

        self.tray.setIcon(
            QIcon(str(ASSETS / "sitting.png"))
        )

        self.tray.setToolTip("Desktop Dog")

        self.trayMenu = self.createMenu(isTray=True)

        self.tray.setContextMenu(self.trayMenu)

        self.tray.activated.connect(self.trayClicked)

        self.tray.show()

    def trayClicked(self, reason):

        if reason == QSystemTrayIcon.ActivationReason.DoubleClick:
            self.toggleVisibility()


# -------------------------------
# START APPLICATION
# -------------------------------

if __name__ == "__main__":

    app = QApplication(sys.argv)

    app.setQuitOnLastWindowClosed(False)

    dog = DesktopDog()
    dog.show()

    sys.exit(app.exec())