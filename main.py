import sys
import random
import math
from pathlib import Path

from PySide6.QtWidgets import (
    QApplication,
    QLabel,
    QMenu,
    QSystemTrayIcon
)

from PySide6.QtCore import Qt, QTimer, QPoint
from PySide6.QtGui import (
    QPixmap,
    QTransform,
    QIcon,
    QCursor
)

BASE_DIR = Path(__file__).resolve().parent
ASSETS = BASE_DIR / "assets" / "dog"


class DesktopDog(QLabel):

    def __init__(self):
        super().__init__()

        self.dogSize = 150
        self.speed = 2
        self.chaseSpeed = 5
        self.direction = 1
        self.state = "walking"

        self.paused = False
        self.following = False
        self.frameIndex = 0

        # Mouse interaction
        self.mouseDown = False
        self.dragging = False
        self.pressPosition = QPoint()
        self.dragOffset = QPoint()

        # Floating hearts
        self.hearts = []

        # Load stationary sprites
        self.sprites = {}

        for pose in ["standing", "sitting", "sleeping"]:
            self.sprites[pose] = self.loadSprite(
                ASSETS / f"{pose}.png"
            )

        # Load walking animation
        self.walkFrames = []

        for i in range(8):
            self.walkFrames.append(
                self.loadSprite(
                    ASSETS / "walk" / f"walk_{i:02}.png"
                )
            )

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

        # Movement timer
        self.moveTimer = QTimer(self)
        self.moveTimer.timeout.connect(self.walk)
        self.moveTimer.start(30)

        # Animation timer
        self.animationTimer = QTimer(self)
        self.animationTimer.timeout.connect(self.animate)
        self.animationTimer.start(110)

        # Random behavior timer
        self.behaviorTimer = QTimer(self)
        self.behaviorTimer.timeout.connect(self.changeBehavior)
        self.behaviorTimer.start(8000)

        # Heart animation timer
        self.heartTimer = QTimer(self)
        self.heartTimer.timeout.connect(self.animateHearts)
        self.heartTimer.start(30)

        self.createTray()
        self.updateSprite()

    # ==================================
    # SPRITES AND ANIMATION
    # ==================================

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

        if self.direction == -1:
            pixmap = pixmap.transformed(
                QTransform().scale(-1, 1)
            )

        self.setPixmap(pixmap)

    def animate(self):

        if self.paused or self.mouseDown:
            return

        if self.state != "walking":
            return

        self.frameIndex = (
            self.frameIndex + 1
        ) % len(self.walkFrames)

        self.updateSprite()

    # ==================================
    # MOVEMENT
    # ==================================

    def walk(self):

        if self.paused or self.mouseDown:
            return

        if self.following:
            self.chaseCursor()
            return

        if self.state != "walking":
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

        if self.paused or self.mouseDown or self.following:
            return

        self.state = random.choices(
            ["walking", "sitting", "sleeping", "standing"],
            weights=[65, 20, 10, 5]
        )[0]

        self.frameIndex = 0
        self.updateSprite()

    # ==================================
    # CURSOR CHASING
    # ==================================

    def playWithMe(self):

        self.paused = False
        self.following = True
        self.state = "walking"
        self.frameIndex = 0

        self.updateSprite()
        self.show()

    def chaseCursor(self):

        cursor = QCursor.pos()

        centerX = self.x() + self.width() // 2
        centerY = self.y() + self.height() // 2

        dx = cursor.x() - centerX
        dy = cursor.y() - centerY

        distance = math.hypot(dx, dy)

        # Sit when close enough to the cursor
        stopDistance = 100

        if distance <= stopDistance:

            if self.state != "sitting":
                self.state = "sitting"
                self.updateSprite()

            return

        # Determine direction
        if dx > 0:
            self.direction = 1
        elif dx < 0:
            self.direction = -1

        # Normalize movement
        step = min(
            self.chaseSpeed,
            distance - stopDistance
        )

        moveX = dx / distance * step
        moveY = dy / distance * step

        newX = round(self.x() + moveX)
        newY = round(self.y() + moveY)

        # Keep dog inside the screen
        newX = max(
            self.screen.left(),
            min(
                newX,
                self.screen.right() - self.width() + 1
            )
        )

        newY = max(
            self.screen.top(),
            min(
                newY,
                self.screen.bottom() - self.height() + 1
            )
        )

        self.state = "walking"

        self.move(newX, newY)
        self.updateSprite()

    # ==================================
    # MOUSE INTERACTION
    # ==================================

    def mousePressEvent(self, event):

        if event.button() == Qt.MouseButton.LeftButton:

            self.mouseDown = True
            self.dragging = False

            self.pressPosition = (
                event.globalPosition().toPoint()
            )

            self.dragOffset = (
                self.pressPosition - self.pos()
            )

            event.accept()

        else:
            super().mousePressEvent(event)

    def mouseMoveEvent(self, event):

        if not self.mouseDown:
            return

        currentPosition = (
            event.globalPosition().toPoint()
        )

        distance = (
            currentPosition - self.pressPosition
        ).manhattanLength()

        # Distinguish clicking from dragging
        if distance >= QApplication.startDragDistance():
            self.dragging = True

        if self.dragging:

            self.state = "standing"

            self.updateSprite()

            newPosition = (
                currentPosition - self.dragOffset
            )

            newX = max(
                self.screen.left(),
                min(
                    newPosition.x(),
                    self.screen.right() - self.width() + 1
                )
            )

            newY = max(
                self.screen.top(),
                min(
                    newPosition.y(),
                    self.screen.bottom() - self.height() + 1
                )
            )

            self.move(newX, newY)

        event.accept()

    def mouseReleaseEvent(self, event):

        if event.button() == Qt.MouseButton.LeftButton:

            if not self.mouseDown:
                return

            if self.dragging:

                # Stay wherever dropped
                self.pauseDog()

            else:

                # A normal click means petting
                self.petDog()

            self.mouseDown = False
            self.dragging = False

            event.accept()

        else:
            super().mouseReleaseEvent(event)

    # ==================================
    # PETTING AND FLOATING HEARTS
    # ==================================

    def petDog(self):

        for i in range(4):

            heart = QLabel("♥", self)

            heart.setWindowFlags(
                Qt.WindowType.FramelessWindowHint |
                Qt.WindowType.WindowStaysOnTopHint |
                Qt.WindowType.Tool |
                Qt.WindowType.WindowTransparentForInput |
                Qt.WindowType.WindowDoesNotAcceptFocus
            )

            heart.setAttribute(
                Qt.WidgetAttribute.WA_TranslucentBackground
            )

            heart.setAttribute(
                Qt.WidgetAttribute.WA_ShowWithoutActivating
            )

            size = random.randint(18, 32)

            heart.setStyleSheet(
                f"""
                color: #FF78A5;
                font-size: {size}px;
                background: transparent;
                """
            )

            heart.resize(45, 45)

            heart.move(
                self.x() + random.randint(30, 100),
                self.y() + random.randint(15, 45)
            )

            heart.show()

            self.hearts.append({
                "widget": heart,
                "life": 40,
                "speed": random.randint(1, 3),
                "drift": random.choice([-1, 0, 1])
            })

    def animateHearts(self):

        for heart in self.hearts[:]:

            widget = heart["widget"]

            heart["life"] -= 1

            widget.move(
                widget.x() + heart["drift"],
                widget.y() - heart["speed"]
            )

            widget.setWindowOpacity(
                max(0, heart["life"] / 40)
            )

            if heart["life"] <= 0:

                widget.hide()
                widget.deleteLater()

                self.hearts.remove(heart)

    def clearHearts(self):

        for heart in self.hearts:
            heart["widget"].hide()
            heart["widget"].deleteLater()

        self.hearts.clear()

    # ==================================
    # USER CONTROLS
    # ==================================

    def pauseDog(self):

        self.paused = True
        self.following = False
        self.state = "sitting"

        self.updateSprite()
        self.show()

    def resumeDog(self):

        self.paused = False
        self.following = False
        self.state = "walking"
        self.frameIndex = 0

        self.updateSprite()
        self.show()

    def sleepDog(self):

        self.paused = True
        self.following = False
        self.state = "sleeping"

        self.updateSprite()
        self.show()

    def hideDog(self):

        self.paused = True
        self.following = False

        self.clearHearts()
        self.hide()

    def showDog(self):

        self.paused = True
        self.following = False
        self.state = "sitting"

        self.updateSprite()
        self.show()

    def toggleVisibility(self):

        if self.isVisible():
            self.hideDog()
        else:
            self.showDog()

    # ==================================
    # RIGHT-CLICK MENU
    # ==================================

    def createMenu(self, isTray=False):

        menu = QMenu()

        menu.addAction(
            "Resume walking",
            self.resumeDog
        )

        menu.addAction(
            "Stay here",
            self.pauseDog
        )

        menu.addAction(
            "Play with me",
            self.playWithMe
        )

        menu.addAction(
            "Go to sleep",
            self.sleepDog
        )

        menu.addSeparator()

        if QSystemTrayIcon.isSystemTrayAvailable():

            menu.addAction(
                "Movie mode / Hide",
                self.hideDog
            )

        if isTray:

            menu.addAction(
                "Show dog",
                self.showDog
            )

        menu.addSeparator()

        menu.addAction(
            "Exit",
            QApplication.instance().quit
        )

        return menu

    def contextMenuEvent(self, event):

        menu = self.createMenu()
        menu.exec(event.globalPos())

    # ==================================
    # SYSTEM TRAY
    # ==================================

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


# ==================================
# START APPLICATION
# ==================================

if __name__ == "__main__":

    app = QApplication(sys.argv)

    app.setQuitOnLastWindowClosed(False)

    dog = DesktopDog()
    dog.show()

    sys.exit(app.exec())