"""Locate a rendered checkerboard and describe the contents of its squares."""
from dataclasses import dataclass, replace
from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np

cv2.setNumThreads(2)
GRID_ROW, GRID_COL = np.indices((8, 8))
PARITY = (GRID_ROW + GRID_COL) % 2
TILE_SIZE = 44


@dataclass(frozen=True)
class Rect:
    x: int
    y: int
    size: int

    @property
    def values(self):
        return self.x, self.y, self.size

    def fits(self, image):
        height, width = image.shape[:2]
        return (self.size >= 64 and self.x >= 0 and self.y >= 0
                and self.x + self.size <= width and self.y + self.size <= height)


def square_to_cell(square, flipped):
    rank, file = divmod(square, 8)
    return (rank, 7 - file) if flipped else (7 - rank, file)


def cell_to_square(row, col, flipped):
    return (row * 8 + 7 - col) if flipped else ((7 - row) * 8 + col)


def _checker_score(image, rect):
    if not rect.fits(image):
        return 0.0
    step = rect.size / 8
    # These samples avoid the central piece artwork and most coordinate labels.
    offsets = np.array([.13, .87, .13, .87])
    xs = np.floor(rect.x + step * (GRID_COL[..., None] + offsets)).astype(int)
    ys = np.floor(rect.y + step * (GRID_ROW[..., None] + offsets[[0, 0, 1, 1]])).astype(int)
    colors = image[ys, xs].astype(np.float32)
    palettes = np.stack([np.median(colors[PARITY == group], axis=(0, 1)) for group in (0, 1)])
    contrast = np.max(np.abs(palettes[0] - palettes[1]))
    if contrast < 13:
        return 0.0
    distance = np.max(np.abs(colors - palettes[PARITY, None, :]), axis=-1)
    return float(np.mean(np.sum(distance < max(11, contrast * .42), axis=-1) >= 2))


def _corners(image):
    offset = 3
    image = cv2.GaussianBlur(image, (3, 3), 0).astype(np.int16)
    top_left = image[:-2 * offset, :-2 * offset]
    top_right = image[:-2 * offset, 2 * offset:]
    bottom_left = image[2 * offset:, :-2 * offset]
    bottom_right = image[2 * offset:, 2 * offset:]
    opposite = np.maximum(np.max(abs(top_left - bottom_right), axis=2),
                          np.max(abs(top_right - bottom_left), axis=2))
    contrast = np.max(abs((top_left + bottom_right) - (top_right + bottom_left)), axis=2)
    mask = ((contrast >= 30) & (opposite <= np.maximum(8, contrast * .20))).astype(np.uint8)
    count, _, stats, centers = cv2.connectedComponentsWithStats(mask, connectivity=8)
    if count <= 1:
        return np.empty((0, 2))
    width = stats[1:, cv2.CC_STAT_WIDTH]
    height = stats[1:, cv2.CC_STAT_HEIGHT]
    area = stats[1:, cv2.CC_STAT_AREA]
    square = (area >= 2) & (width <= 10) & (height <= 10) & (width <= 2 * height) & (height <= 2 * width)
    indices = np.flatnonzero(square)
    if len(indices) > 650:
        indices = indices[np.argsort(area[indices], kind='stable')[-650:]]
    # A split between adjacent pixels lies half a pixel past their centers.
    return centers[1:][indices] + offset + .5


def _refine(rect, corners):
    x, y, size = rect.values
    pitch = size / 8
    relative = (corners - (x, y)) / pitch
    nearest = np.rint(relative)
    mask = (np.max(np.abs(relative - nearest), axis=1) * pitch < 5.5)
    mask &= np.all((nearest >= 1) & (nearest <= 7), axis=1)
    if np.count_nonzero(mask) < 12:
        return rect
    coords, grid = corners[mask], nearest[mask]
    design = np.zeros((len(coords) * 2, 3))
    design[::2, 0] = 1
    design[1::2, 1] = 1
    design[:, 2] = grid.ravel()
    left, top, step = np.linalg.lstsq(design, coords.ravel(), rcond=None)[0]
    return Rect(round(left), round(top), round(step * 8))


def find_board(image, previous=None):
    """Find a visible square 8×8 board in one monitor image."""
    scale = min(1.0, 1280 / max(image.shape[:2]))
    small = cv2.resize(image, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA) if scale < 1 else image
    corners = _corners(small)
    if len(corners) < 12:
        return None
    height, width = small.shape[:2]
    field = np.ones((height, width), dtype=np.uint8)
    points = np.round(corners).astype(int)
    field[points[:, 1], points[:, 0]] = 0
    distance = cv2.distanceTransform(field, cv2.DIST_L2, 3)

    if previous:
        prior = Rect(*(round(value * scale) for value in previous.values))
        adjusted = _refine(prior, corners)
        if _checker_score(small, adjusted) >= .88:
            x = np.rint(adjusted.x + (np.arange(1, 8) * adjusted.size / 8)).astype(int)
            y = np.rint(adjusted.y + (np.arange(1, 8) * adjusted.size / 8)).astype(int)
            if np.count_nonzero(distance[np.ix_(y, x)] < 4) >= 20:
                return Rect(*(round(value / scale) for value in adjusted.values))

    delta_x = corners[None, :, 0] - corners[:, None, 0]
    delta_y = corners[None, :, 1] - corners[:, None, 1]
    head, tail = np.nonzero((delta_x >= 10) & (delta_x <= min(width, height) / 8 + 2)
                            & (np.abs(delta_y) <= 3.0))
    if len(head) == 0:
        return None
    base = corners[head]
    pitch = delta_x[head, tail]
    base[:, 1] = (base[:, 1] + corners[tail, 1]) / 2
    p = np.rint(base).astype(int)
    step = np.rint(pitch).astype(int)
    above = np.clip(p[:, 1] - step, 0, height - 1)
    below = np.clip(p[:, 1] + step, 0, height - 1)
    support = (np.minimum(distance[above, p[:, 0]], distance[below, p[:, 0]]) < 4)
    support &= (np.minimum(distance[above, points[tail, 0]], distance[below, points[tail, 0]]) < 5)
    base, pitch = base[support], pitch[support]
    if not len(base):
        return None

    proposals_x = (base[:, 0, None, None] - pitch[:, None, None] * np.arange(1, 7)[None, :, None])
    proposals_y = (base[:, 1, None, None] - pitch[:, None, None] * np.arange(1, 8)[None, None, :])
    shape = (len(base), 6, 7)
    proposals = np.column_stack([np.broadcast_to(value, shape).ravel()
                                 for value in (proposals_x, proposals_y, (8 * pitch)[:, None, None])])
    proposals = np.rint(proposals).astype(int)
    x, y, size = proposals.T
    proposals = proposals[(x >= 0) & (y >= 0) & (x + size <= width) & (y + size <= height)]
    if not len(proposals):
        return None
    _, unique = np.unique(np.round(proposals / 3), axis=0, return_index=True)
    proposals = proposals[unique]
    grid = np.arange(1, 8) / 8
    study_x = np.rint(proposals[:, 0, None] + proposals[:, 2, None] * grid).astype(int)
    study_y = np.rint(proposals[:, 1, None] + proposals[:, 2, None] * grid).astype(int)
    counts = np.count_nonzero(distance[study_y[:, :, None], study_x[:, None, :]] < 4.8, axis=(1, 2))
    best = None
    best_score = 0.0
    for index in np.argsort(counts)[-24:][::-1]:
        if counts[index] < 17:
            break
        rect = _refine(Rect(*map(int, proposals[index])), corners)
        checker = _checker_score(small, rect)
        score = checker + counts[index] / 360
        if checker >= .84 and score > best_score:
            best = rect
            best_score = score
    if best is not None:
        return Rect(*(round(value / scale) for value in best.values))
    return None


@dataclass(frozen=True)
class Tile:
    shape: np.ndarray
    light: float
    texture: float
    background: tuple = ()
    rank_mark: np.ndarray | None = None
    gray: np.ndarray | None = None

    @property
    def occupied(self):
        return bool(self.shape.sum() >= 36)

    def distance(self, other):
        if self.occupied != other.occupied:
            return 1.0
        if not self.occupied:
            return 0.0
        union = np.maximum(self.shape, other.shape).sum()
        intersection = np.minimum(self.shape, other.shape).sum()
        return float(.70 * (1 - intersection / union)
                     + .24 * abs(self.light - other.light)
                     + .06 * abs(self.texture - other.texture))

    def same_artwork(self, other):
        """Compare the piece itself when a highlight expands its foreground mask."""
        if self.gray is None or other.gray is None or not self.occupied or not other.occupied:
            return False
        overlap = (self.shape != 0) & (other.shape != 0)
        smaller = self.shape if self.shape.sum() <= other.shape.sum() else other.shape
        if overlap.sum() < .92 * smaller.sum():
            return False
        # Antialiased edge pixels blend with the highlight. The solid interior
        # still contains the original piece artwork at the same location.
        interior = cv2.erode(smaller, np.ones((3, 3), np.uint8)).astype(bool)
        same = np.abs(self.gray.astype(np.int16) - other.gray) <= 20
        return interior.sum() >= 36 and np.count_nonzero(interior & overlap & same) >= .90 * interior.sum()


def read_tile(image):
    height, width = image.shape[:2]
    if width != TILE_SIZE or height != TILE_SIZE:
        image = cv2.resize(image, (TILE_SIZE, TILE_SIZE), interpolation=cv2.INTER_AREA)
    corners = np.concatenate([image[y:y+5, x:x+5].reshape(-1, 3)
                              for y in (4, 35) for x in (4, 35)])
    base = np.median(corners, axis=0)
    background = tuple(int(value) for value in base)
    background_delta = np.max(np.abs(corners - base), axis=1)
    # Labels can cover two corners of h8. Cap their effect on piece contrast.
    threshold = np.clip(np.percentile(background_delta, 67) * 2 + 5, 20, 40)
    delta = np.max(np.abs(image[3:-3, 3:-3].astype(np.float32) - base), axis=-1)
    mask = (delta > threshold).astype(np.uint8)
    count, labels, stats, _ = cv2.connectedComponentsWithStats(mask, connectivity=8)
    if count <= 1:
        return Tile(np.zeros((38, 38), dtype=np.uint8), 0.0, 0.0, background)
    # Ignore disconnected notation, cursor fragments and isolated anti-aliasing.
    labels_near_center = np.unique(labels[7:-7, 7:-7])
    connected = np.zeros(count, dtype=bool)
    connected[labels_near_center] = True
    connected &= stats[:, cv2.CC_STAT_AREA] >= 12
    connected[0] = False
    mask = connected[labels].astype(np.uint8)
    # A centered circular move hint has a compact, nearly solid, square bounding box.
    if 36 <= mask.sum() <= 190:
        x, y, w, h = cv2.boundingRect(mask)
        if (abs(w - h) <= 2 and max(w, h) <= 16
                and abs(x + w / 2 - 19) <= 2 and abs(y + h / 2 - 19) <= 2
                and .62 <= mask.sum() / (w * h) <= .9):
            mask.fill(0)
    if mask.sum() < 36:
        return Tile(mask, 0.0, 0.0, background)
    gray = cv2.cvtColor(image[3:-3, 3:-3], cv2.COLOR_BGR2GRAY)
    pixels = gray[mask > 0]
    return Tile(mask, float(np.median(pixels) / 255), float(np.std(pixels) / 128), background, gray=gray)


def read_tiles(image, rect):
    crop = image[rect.y:rect.y + rect.size, rect.x:rect.x + rect.size]
    size = TILE_SIZE
    board = cv2.resize(crop, (8 * size, 8 * size), interpolation=cv2.INTER_AREA)
    samples = board.reshape(8, size, 8, size, 3).transpose(0, 2, 1, 3, 4)
    tiles = [read_tile(tile) for row in samples for tile in row]
    for row in range(8):
        tile = samples[row, 0].astype(np.float32)
        background = np.median(tile[:3, 15:30], axis=(0, 1))
        contrast = np.max(abs(tile[2:15, 1:10] - background), axis=2)
        mark = (contrast > max(20, .4 * contrast.max())).astype(np.float32)
        tiles[row * 8] = replace(tiles[row * 8], rank_mark=mark)
    return tuple(tiles)


@lru_cache(maxsize=1)
def _rank_samples():
    with np.load(Path(__file__).with_name('chesscom_shapes.npz'), allow_pickle=False) as data:
        return data['ranks']


def labeled_orientation(tiles):
    """Read the order of the eight printed ranks when the labels are recognizable."""
    marks = [tile.rank_mark for tile in tiles[::8]]
    if any(mark is None for mark in marks):
        return None
    padded = [np.pad(mark, 2) for mark in marks]
    reference = _rank_samples()
    scores = []
    for order in (reference, reference[::-1]):
        matches = [cv2.matchTemplate(mark, rank, cv2.TM_CCORR_NORMED).max()
                   for mark, rank in zip(padded, order)]
        scores.append(float(np.mean(matches)))
    if max(scores) >= .78 and abs(scores[0] - scores[1]) >= .08:
        return scores[1] > scores[0]
    return None
