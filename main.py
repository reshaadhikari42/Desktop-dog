import sys
import random
import math
from pathlib import Path

from PySide6.QtWidgets import QApplication, QLabel, QMenu, QSystemTrayIcon
from PySide6.QtCore import Qt, QTimer, QPoint, QRect, QRectF
from PySide6.QtGui import (
    QColor, QIcon, QPainter, QPen, QPixmap, QPolygon, QTransform,
)

BASE_DIR = Path(__file__).resolve().parent
ASSETS = BASE_DIR / "assets" / "dog"


class DesktopDog(QLabel):
    """A desktop companion with happy idle and walking artwork."""

    WALK_FRAME_MS = 110
    FETCH_FRAME_MS = 75
    WAG_MS = 55
    PET_MS = 1850
    TICK_MS = 30
    SPEED = 2
    FETCH_SPEED = 7
    DOG_SIZE = 150

    # Mouth anchors on the new happy walking sprites (419 x 318).
    # The ball follows the mouth while he carries it.
    MOUTHS = (
        (351, 154), (352, 154), (352, 154), (352, 154),
        (351, 155), (352, 155), (352, 155), (352, 155),
    )

    WAG_PHASES = (-0.30, -0.15, 0.0, 0.15, 0.30, 0.15, 0.0, -0.15)

    def __init__(self):
        super().__init__()
        self.dogSize = self.DOG_SIZE
        self.speed = self.SPEED
        self.direction = 1
        self.state = "standing"
        self.paused = False
        self.frameIndex = 0
        self.wagIndex = 0
        self.mouseDown = False
        self.dragging = False
        self.pressPosition = QPoint()
        self.dragOffset = QPoint()
        self.hearts = []
        self.petRestore = None
        self.fetch = None

        self.sprites = {
            pose: self.loadSprite(ASSETS / f"{pose}.png")
            for pose in ("standing", "sitting", "sleeping")
        }
        self.sprites["standing"] = self.loadSprite(ASSETS / "standing_happy.png")

        self.blushSprite = self.makeBlushSprite(
            self.loadOriginal(ASSETS / "sitting.png")
        )

        # Pre-render tail variations of the new happy walking art.
        # No extra Python packages or per-frame file loading are needed.
        self.walkFrames = []
        for i in range(8):
            sprite = self.loadOriginal(ASSETS / "walk_happy" / f"walk_{i:02}.png")
            phases = [
                self.makeHappyWalk(sprite, i, amount)
                for amount in self.WAG_PHASES
            ]
            self.walkFrames.append(phases)

        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAlignment(
            Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignBottom
        )
        self.resize(self.dogSize, self.dogSize)
        self.screen = QApplication.primaryScreen().availableGeometry()
        self.move(
            self.clampX(self.screen.left() + 300),
            self.screen.bottom() - self.height() + 1,
        )

        # The ball is its own small transparent, click-through window.
        self.ball = QLabel(self)
        self.ball.setWindowFlags(self.effectWindowFlags())
        self.ball.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.ball.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.ball.setFixedSize(24, 24)
        self.ball.setPixmap(self.makeBallSprite())
        self.ball.hide()

        self.moveTimer = QTimer(self)
        self.moveTimer.timeout.connect(self.walk)
        self.moveTimer.start(self.TICK_MS)

        self.animationTimer = QTimer(self)
        self.animationTimer.timeout.connect(self.animate)
        self.animationTimer.start(self.WALK_FRAME_MS)

        self.wagTimer = QTimer(self)
        self.wagTimer.timeout.connect(self.wag)
        self.wagTimer.start(self.WAG_MS)

        self.behaviorTimer = QTimer(self)
        self.behaviorTimer.timeout.connect(self.changeBehavior)
        self.behaviorTimer.setSingleShot(True)

        self.heartTimer = QTimer(self)
        self.heartTimer.timeout.connect(self.animateHearts)
        self.heartTimer.start(30)

        self.petTimer = QTimer(self)
        self.petTimer.setSingleShot(True)
        self.petTimer.timeout.connect(self.finishPet)

        self.createTray()
        self.updateSprite()
        self.scheduleNextBehavior()

    # ==============================================================
    # SPRITES / EXPRESSIONS
    # ==============================================================

    def loadOriginal(self, path):
        pixmap = QPixmap(str(path))
        if pixmap.isNull():
            raise FileNotFoundError(f"Could not load sprite: {path}")
        return pixmap

    def scaleSprite(self, pixmap):
        return pixmap.scaled(
            self.dogSize,
            self.dogSize,
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.FastTransformation,
        )

    def loadSprite(self, path):
        return self.scaleSprite(self.loadOriginal(path))

    @staticmethod
    def pixelPolygon(painter, points, color):
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(color))
        painter.drawPolygon(QPolygon([QPoint(x, y) for x, y in points]))

    def makeHappyWalk(self, sprite, index, amount):
        """Wag the tail of the new happy artwork from its base."""
        result = sprite.copy()
        painter = QPainter(result)

        # Only the upper tail is transformed; the root/body stays stationary.
        # The shear falls to zero at the cut, so no visible hinge is needed.
        # Coordinates are expressed relative to the original image dimensions.
        cut = round(sprite.height() * 130 / 318)
        tailWidth = round(sprite.width() * 170 / 419)
        tail = sprite.copy(0, 0, tailWidth, cut)
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Clear)
        painter.fillRect(QRect(0, 0, tailWidth, cut), Qt.GlobalColor.transparent)
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
        painter.save()
        painter.setTransform(QTransform(1, 0, amount, 1, -amount * cut, 0))
        painter.drawPixmap(0, 0, tail)
        painter.restore()

        painter.end()
        return self.scaleSprite(result)

    def makeBlushSprite(self, sprite):
        """Petting-only cheeks; the ordinary sitting/staring art is untouched."""
        result = sprite.copy()
        painter = QPainter(result)
        painter.scale(sprite.width() / 627.0, sprite.height() / 627.0)

        # The two cheek patches follow the face's slightly tilted perspective.
        for cx, cy, scale in ((304, 273, 1.0), (449, 247, 0.82)):
            painter.save()
            painter.translate(cx, cy)
            painter.scale(scale, scale)
            painter.setOpacity(0.72)
            self.pixelPolygon(
                painter,
                [(-27, -7), (-20, -7), (-20, -13), (17, -13),
                 (17, -8), (24, -8), (24, 8), (18, 8),
                 (18, 13), (-20, 13), (-20, 8), (-27, 8)],
                "#EF8C98",
            )
            painter.setOpacity(0.72)
            for dx in (-12, 0, 12):
                painter.fillRect(QRect(dx, -4, 5, 9), QColor("#FFC5BD"))
            painter.restore()

        painter.end()
        return self.scaleSprite(result)

    def makeBallSprite(self):
        ball = QPixmap(24, 24)
        ball.fill(Qt.GlobalColor.transparent)
        painter = QPainter(ball)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(QColor("#506B31"), 1.5))
        painter.setBrush(QColor("#B7DD69"))
        painter.drawEllipse(QRectF(2, 2, 20, 20))
        painter.setPen(QPen(QColor("#F2F4CA"), 1.7))
        painter.drawArc(QRectF(-4, 5, 16, 16), -65 * 16, 166 * 16)
        painter.drawArc(QRectF(12, 3, 15, 16), 105 * 16, 166 * 16)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#F5FFD0"))
        painter.drawEllipse(QRectF(7, 5, 5, 3))
        painter.end()
        return ball

    def updateSprite(self):
        if self.state == "walking":
            pixmap = self.walkFrames[self.frameIndex][self.wagIndex]
        elif self.state == "petting":
            pixmap = self.blushSprite
        else:
            pixmap = self.sprites[self.state]

        if self.direction == -1:
            pixmap = pixmap.transformed(QTransform().scale(-1, 1))
        self.setPixmap(pixmap)

    def animate(self):
        if self.paused or self.mouseDown or self.state != "walking":
            return
        self.frameIndex = (self.frameIndex + 1) % len(self.walkFrames)
        self.updateSprite()

    def wag(self):
        if self.paused or self.mouseDown or self.state != "walking":
            return
        self.wagIndex = (self.wagIndex + 1) % len(self.WAG_PHASES)
        self.updateSprite()

    def setState(self, state, paused=None):
        self.state = state
        if paused is not None:
            self.paused = paused
        self.frameIndex = 0
        self.wagIndex = 0
        self.updateSprite()
        if hasattr(self, "behaviorTimer"):
            self.scheduleNextBehavior()

    # ==============================================================
    # MOVEMENT / ORDINARY BEHAVIOR
    # ==============================================================

    def clampX(self, x):
        return max(
            self.screen.left(),
            min(round(x), self.screen.right() - self.width() + 1),
        )

    def clampY(self, y):
        return max(
            self.screen.top(),
            min(round(y), self.screen.bottom() - self.height() + 1),
        )

    def walk(self):
        if self.mouseDown:
            return
        if self.fetch is not None:
            self.updateFetch()
            return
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

    def scheduleNextBehavior(self):
        self.behaviorTimer.stop()
        if self.paused or self.fetch or self.petRestore:
            return

        # Spend far more time resting than pacing around the desktop.
        seconds = {
            "standing": (28, 50),
            "sitting": (24, 45),
            "sleeping": (40, 75),
            "walking": (5, 8),
        }.get(self.state, (28, 50))

        self.behaviorTimer.start(random.randint(*seconds) * 1000)

    def changeBehavior(self):
        if self.paused or self.fetch or self.petRestore:
            return
        if self.mouseDown:
            self.behaviorTimer.start(1000)
            return

        if self.state == "walking":
            state = random.choices(
                ["standing", "sitting", "sleeping"],
                weights=[65, 25, 10],
            )[0]
        else:
            state = random.choices(
                ["standing", "sitting", "sleeping", "walking"],
                weights=[35, 20, 10, 35],
            )[0]
        self.setState(state, paused=False)

    # ==============================================================
    # FETCH — throw, bounce, run after the ball, carry it back
    # ==============================================================

    @staticmethod
    def effectWindowFlags():
        return (
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowTransparentForInput
            | Qt.WindowType.WindowDoesNotAcceptFocus
        )

    def mouthPosition(self):
        # Walking sprite is 150 x ~114 and aligned to the window bottom.
        # The ball follows the mouth through all the walking frames.
        x, y = self.MOUTHS[self.frameIndex]
        pixmap = self.walkFrames[self.frameIndex][self.wagIndex]
        localX = x / 419.0 * pixmap.width()
        if self.direction == -1:
            localX = self.width() - localX
        localY = self.height() - pixmap.height() + y / 318.0 * pixmap.height()
        return (self.x() + localX, self.y() + localY)

    def moveBall(self, x, y):
        # Keep the visual ball on screen, even when the dog hugs an edge.
        half = self.ball.width() // 2
        x = max(self.screen.left() + half, min(x, self.screen.right() - half + 1))
        y = max(self.screen.top() + half, min(y, self.screen.bottom() - half + 1))
        self.ball.move(round(x) - half, round(y) - half)
        self.ball.show()
        self.ball.raise_()

    def throwBall(self):
        if self.mouseDown:
            return
        self.cancelPet()
        self.cancelFetch()
        self.show()

        origin = self.x()
        leftRoom = origin - self.screen.left()
        rightRoom = (self.screen.right() - self.width() + 1) - origin
        side = self.direction
        if (rightRoom if side == 1 else leftRoom) < 160:
            side = 1 if rightRoom >= leftRoom else -1
        room = rightRoom if side == 1 else leftRoom
        distance = min(700, room)
        if distance < 1:
            # No room to play on a very narrow display- just stay put.
            self.pauseDog()
            return

        self.direction = side
        self.animationTimer.setInterval(self.FETCH_FRAME_MS)
        self.wagTimer.setInterval(40)
        self.setState("walking", paused=False)

        target = self.clampX(origin + side * distance)
        mouthX, mouthY = self.mouthPosition()
        landingX = target + (mouthX - origin)
        groundY = self.y() + self.height() - 12
        self.fetch = {
            "origin": origin, "target": target, "side": side,
            "startX": mouthX, "startY": mouthY,
            "landX": landingX, "groundY": groundY,
            "ticks": 0, "stage": "throw", "pickupTicks": 0,
            "returnTicks": 0,
        }
        self.behaviorTimer.stop()
        self.moveBall(mouthX, mouthY)

    def moveTowards(self, target, speed):
        dx = target - self.x()
        if dx:
            side = 1 if dx > 0 else -1
            if side != self.direction:
                self.direction = side
                self.updateSprite()
            self.move(self.clampX(self.x() + side * min(abs(dx), speed)), self.y())
        return self.x() == target

    def updateFetch(self):
        game = self.fetch
        stage = game["stage"]
        if stage == "throw":
            # A short arc, followed by a little bounce. He runs after it.
            game["ticks"] += 1
            tick = game["ticks"]
            flight = 22
            bounce = 7
            reached = self.moveTowards(game["target"], self.FETCH_SPEED)
            if tick <= flight:
                t = tick / flight
                bx = game["startX"] + (game["landX"] - game["startX"]) * t
                by = (1 - t) * game["startY"] + t * game["groundY"] - 4 * 95 * t * (1 - t)
            elif tick <= flight + bounce:
                t = (tick - flight) / bounce
                bx = game["landX"]
                by = game["groundY"] - 4 * 18 * t * (1 - t)
            else:
                bx, by = game["landX"], game["groundY"]
            self.moveBall(bx, by)
            if reached and tick >= flight + bounce:
                game["stage"] = "pickup"
                game["pickupTicks"] = 0
        elif stage == "pickup":
            game["pickupTicks"] += 1
            t = min(game["pickupTicks"] / 6.0, 1)
            mx, my = self.mouthPosition()
            self.moveBall(
                game["landX"] + (mx - game["landX"]) * t,
                game["groundY"] + (my - game["groundY"]) * t,
            )
            if t == 1:
                game["stage"] = "return"
        elif stage == "return":
            reached = self.moveTowards(game["origin"], self.FETCH_SPEED)
            self.moveBall(*self.mouthPosition())
            if reached:
                game["stage"] = "celebrate"
                game["returnTicks"] = 0
                self.ball.hide()
                self.setState("sitting", paused=True)
                self.spawnHearts(2)
        elif stage == "celebrate":
            game["returnTicks"] += 1
            if game["returnTicks"] >= 35:
                self.cancelFetch()
                # Stay and look at you after fetch. Throw again or resume
                # walking from the menu whenever you want.
                self.setState("sitting", paused=True)

    def cancelFetch(self):
        self.fetch = None
        self.ball.hide()
        self.animationTimer.setInterval(self.WALK_FRAME_MS)
        self.wagTimer.setInterval(self.WAG_MS)

    # ==============================================================
    # MOUSE INTERACTION
    # ==============================================================

    @staticmethod
    def eventPosition(event):
        return event.globalPosition().toPoint()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.mouseDown = True
            self.dragging = False
            self.pressPosition = self.eventPosition(event)
            self.dragOffset = self.pressPosition - self.pos()
            event.accept()
        else:
            super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if not self.mouseDown:
            return
        currentPosition = self.eventPosition(event)
        distance = (currentPosition - self.pressPosition).manhattanLength()
        if distance >= QApplication.startDragDistance() and not self.dragging:
            self.dragging = True
            self.cancelPet()
            self.cancelFetch()
            self.setState("standing", paused=True)
        if self.dragging:
            newPosition = currentPosition - self.dragOffset
            self.move(self.clampX(newPosition.x()), self.clampY(newPosition.y()))
        event.accept()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            if not self.mouseDown:
                return
            wasDragging = self.dragging
            self.mouseDown = False
            self.dragging = False
            if wasDragging:
                self.pauseDog()
            else:
                self.petDog()
            event.accept()
        else:
            super().mouseReleaseEvent(event)

    # ==============================================================
    # PETTING / BLUSH / FLOATING HEARTS
    # ==============================================================

    def petDog(self):
        if self.fetch is not None:
            self.cancelFetch()
            self.setState("sitting", paused=True)
        if self.petRestore is None:
            self.petRestore = (self.state, self.paused)
        self.setState("petting", paused=True)
        self.spawnHearts(4)
        # Repeated clicks extend the blush rather than resetting his old state.
        self.petTimer.start(self.PET_MS)

    def finishPet(self):
        previous = self.petRestore
        self.petRestore = None
        if previous is not None:
            self.setState(previous[0], paused=previous[1])

    def cancelPet(self):
        self.petTimer.stop()
        if self.petRestore is not None:
            previous = self.petRestore
            self.petRestore = None
            self.setState(previous[0], paused=previous[1])

    def spawnHearts(self, count):
        for _ in range(count):
            heart = QLabel("♥", self)
            heart.setWindowFlags(self.effectWindowFlags())
            heart.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
            heart.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
            size = random.randint(18, 32)
            heart.setStyleSheet(
                f"color: #FF78A5; font-size: {size}px; background: transparent;"
            )
            heart.resize(45, 45)
            heart.move(
                self.x() + random.randint(30, 100),
                self.y() + random.randint(15, 45),
            )
            heart.show()
            self.hearts.append({
                "widget": heart, "life": 40,
                "speed": random.randint(1, 3),
                "drift": random.choice([-1, 0, 1]),
            })

    def animateHearts(self):
        for heart in self.hearts[:]:
            widget = heart["widget"]
            heart["life"] -= 1
            widget.move(widget.x() + heart["drift"], widget.y() - heart["speed"])
            widget.setWindowOpacity(max(0, heart["life"] / 40))
            if heart["life"] <= 0:
                widget.hide()
                widget.deleteLater()
                self.hearts.remove(heart)

    def clearHearts(self):
        for heart in self.hearts:
            heart["widget"].hide()
            heart["widget"].deleteLater()
        self.hearts.clear()

    # ==============================================================
    # CONTROLS
    # ==============================================================

    def pauseDog(self):
        self.cancelPet()
        self.cancelFetch()
        self.setState("sitting", paused=True)
        self.show()

    def resumeDog(self):
        self.cancelPet()
        self.cancelFetch()
        self.setState("walking", paused=False)
        self.show()

    def sleepDog(self):
        self.cancelPet()
        self.cancelFetch()
        self.setState("sleeping", paused=True)
        self.show()

    def hideDog(self):
        self.cancelPet()
        self.cancelFetch()
        self.paused = True
        self.clearHearts()
        self.hide()

    def showDog(self):
        self.pauseDog()

    def toggleVisibility(self):
        if self.isVisible():
            self.hideDog()
        else:
            self.showDog()

    def createMenu(self, isTray=False):
        menu = QMenu()
        menu.addAction("Resume walking", self.resumeDog)
        menu.addAction("Stay here", self.pauseDog)
        menu.addAction("Throw ball", self.throwBall)
        menu.addAction("Go to sleep", self.sleepDog)
        menu.addSeparator()
        if QSystemTrayIcon.isSystemTrayAvailable():
            menu.addAction("Movie mode / Hide", self.hideDog)
        if isTray:
            menu.addAction("Show dog", self.showDog)
        menu.addSeparator()
        menu.addAction("Exit", QApplication.instance().quit)
        return menu

    def contextMenuEvent(self, event):
        menu = self.createMenu()
        menu.exec(event.globalPos())

    def createTray(self):
        self.tray = QSystemTrayIcon(self)
        self.tray.setIcon(QIcon(str(ASSETS / "sitting.png")))
        self.tray.setToolTip("Desktop Dog")
        self.trayMenu = self.createMenu(isTray=True)
        self.tray.setContextMenu(self.trayMenu)
        self.tray.activated.connect(self.trayClicked)
        if QSystemTrayIcon.isSystemTrayAvailable():
            self.tray.show()

    def trayClicked(self, reason):
        if reason == QSystemTrayIcon.ActivationReason.DoubleClick:
            self.toggleVisibility()


if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    dog = DesktopDog()
    dog.show()
    sys.exit(app.exec())
