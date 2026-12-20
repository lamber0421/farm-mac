from dataclasses import dataclass, field
from datetime import datetime
import json
import math
from pathlib import Path
import random
import sys
import pygame
from crop_sprites import (
    SEED_DROP_POOL, get_crop_cn_name, is_regrow_crop,
    load_crop_zip_sprites,
)
from trading_system import TradingSystem, SEED_UNLOCK_LEVELS


def get_runtime_root() -> Path:
    if getattr(sys, "frozen", False):
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            return Path(meipass)
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


def get_user_data_root() -> Path:
    if getattr(sys, "frozen", False) and sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "FarmStory"
    return get_runtime_root()


def resolve_bgm_dir(root: Path) -> Path:
    for name in ("bgm", "BGM"):
        candidate = root / name
        if candidate.exists() and candidate.is_dir():
            return candidate
    return root / "bgm"


ASSET_DIR = get_runtime_root()
USER_DATA_DIR = get_user_data_root()
SAVES_DIR = USER_DATA_DIR / "saves"
SAVE_PATH = USER_DATA_DIR / "save_data.json"
SETTINGS_PATH = USER_DATA_DIR / "game_settings.json"
CUT_SPRITES_DIR = ASSET_DIR / "cut_sprites"
HOUSE_SPRITE_PATH = ASSET_DIR / "初始小屋" / "小屋.png"
BGM_DIR = resolve_bgm_dir(ASSET_DIR)
BGM_END_EVENT = pygame.USEREVENT + 11
BGM_EXTS = {".ogg", ".mp3", ".wav", ".flac"}
SHEET_NAMES = {"花.jpeg", "農作物.jpeg"}

SCREEN_WIDTH = 1280
SCREEN_HEIGHT = 720

TILE_SIZE = 64
GRID_COLS = 36
GRID_ROWS = 38
WORLD_WIDTH = GRID_COLS * TILE_SIZE
WORLD_HEIGHT = GRID_ROWS * TILE_SIZE
BORDER_MARGIN_TILES = 1

# 小屋往左一格，且不可互動寬度減一（3x3 格），y = 0
HOUSE_TILE_SIZE = (3, 3)
HOUSE_TILE_POS = (
    float(GRID_COLS - BORDER_MARGIN_TILES - HOUSE_TILE_SIZE[0] - 1),
    0.0,
)

# 白天 5 分鐘 + 夜晚 5 分鐘 = 1 完整日（1440 遊戲分鐘 / 600 秒）
DAY_REAL_SECONDS = 600.0
GAME_MINUTES_PER_REAL_SEC = 1440.0 / DAY_REAL_SECONDS

# 一般作物：現實時間（只在已澆水、遊戲運行時累積）。
# 可再生作物首次成熟也使用現實時間；收成後改為遊戲時間，兩個遊戲日再次結果。
CROP_GROWTH_SECONDS = {
    "bamboo": 480, "beetroot": 360, "berry": 420,
    "broccoli": 420, "carrot": 240, "cauliflower": 480,
    "celery": 360, "corn": 420, "eggplant": 480,
    "grape": 480, "leek": 300, "lettuce": 180,
    "onion": 360, "pepper": 480, "potato": 360,
    "pumpkin": 480, "radish": 240, "tomato": 420,
    "wheat": 180,
}
REGROW_GAME_MINUTES = 2 * 1440
QUICK_GROWTH_MULTIPLIER = 30.0
MAX_FARMING_LEVEL = 30
CROP_HARVEST_EXP = {name: 5 for name in (
    "bamboo", "beetroot", "berry", "broccoli", "carrot", "cauliflower",
    "celery", "corn", "eggplant", "grape", "leek", "lettuce", "onion",
    "pepper", "potato", "pumpkin", "radish", "tomato", "wheat",
)}


def farming_exp_required(level: int) -> int:
    return 100 + 50 * (max(1, int(level)) - 1)


def load_game_settings() -> dict:
    defaults = {"brightness": 1.0, "quick_growth": False, "language": "zh_tw", "bgm_volume": 0.5}
    settings_path = SETTINGS_PATH
    if not settings_path.exists() and USER_DATA_DIR != ASSET_DIR:
        settings_path = ASSET_DIR / "game_settings.json"
    try:
        data = json.loads(settings_path.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            defaults["brightness"] = max(0.4, min(1.4, float(data.get("brightness", 1.0))))
            defaults["quick_growth"] = bool(data.get("quick_growth", False))
            defaults["language"] = "zh_cn" if data.get("language") == "zh_cn" else "zh_tw"
            defaults["bgm_volume"] = max(0.0, min(1.0, float(data.get("bgm_volume", 0.5))))
    except (OSError, ValueError, TypeError):
        pass
    return defaults


def save_game_settings(
    brightness: float,
    quick_growth: bool,
    language: str | None = None,
    bgm_volume: float | None = None,
) -> None:
    prev = load_game_settings()
    lang = language if language in ("zh_tw", "zh_cn") else prev["language"]
    vol = prev["bgm_volume"] if bgm_volume is None else max(0.0, min(1.0, float(bgm_volume)))
    try:
        USER_DATA_DIR.mkdir(parents=True, exist_ok=True)
        SETTINGS_PATH.write_text(
            json.dumps(
                {
                    "brightness": round(float(brightness), 2),
                    "quick_growth": bool(quick_growth),
                    "language": lang,
                    "bgm_volume": round(vol, 2),
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
    except OSError as exc:
        print(f"[警告] 無法保存遊戲設定：{exc}")


FPS = 60
SEED = 42
TREE_SCALE = 0.225
BORDER_SPACING = 65
NUM_ROCKS = 0
ROCK_SCALE = 0.45

INITIAL_WEED_COUNT = 32
DAILY_WEED_SPAWN_COUNT = 8
WEED_TYPES = ["weed_tuft"]

UNIFORM_CHAR_HEIGHT = 76
WHITE_THRESHOLD = 242

LANG_MODE = "zh_tw"

_TW_TO_CN = str.maketrans({
    "背": "背", "關": "关", "閉": "闭", "拿": "拿", "放": "放", "換": "换", "鍵": "键", "堆": "堆",
    "角": "角", "色": "色", "狀": "状", "態": "态", "生": "生", "命": "命", "值": "值", "體": "体",
    "力": "力", "天": "天", "數": "数", "等": "等", "級": "级", "金": "金", "幣": "币", "座": "座",
    "標": "标", "物": "物", "品": "品", "欄": "栏", "工": "工", "具": "具", "滾": "滚", "輪": "轮",
    "切": "切", "遊": "游", "外": "外", "邊": "边", "界": "界", "禁": "禁", "耕": "耕", "成": "成",
    "熟": "熟", "長": "长", "雜": "杂", "草": "草", "除": "除", "濕": "湿", "已": "已", "存": "存",
    "檔": "档", "讀": "读", "語": "语", "言": "言", "簡": "简", "繁": "繁", "中": "中", "文": "文",
    "需": "需", "著": "着", "鐮": "镰", "刀": "刀", "才": "才", "能": "能", "滿": "满", "收": "收",
    "翻": "翻", "土": "土", "灑": "洒", "水": "水", "壺": "壶", "澆": "浇", "播": "播", "種": "种",
    "清": "清", "作": "作", "復": "复", "原": "原", "取": "取", "消": "消", "空": "空", "手": "手",
    "鋤": "锄", "頭": "头", "小": "小", "麥": "麦", "伐": "伐", "木": "木", "斧": "斧", "未": "未",
    "知": "知", "互": "互", "動": "动", "走": "走", "行": "行", "屋": "屋", "暫": "暂", "停": "停",
    "整": "整", "理": "理", "繼": "继", "續": "续", "離": "离", "開": "开", "設": "设", "定": "定",
    "網": "网", "格": "格", "顯": "显", "示": "示", "刪": "删", "載": "载", "入": "入", "亮": "亮",
    "度": "度", "滑": "滑", "桿": "杆", "音": "音",
})

_AMBIENT_KEYFRAMES: tuple[tuple[int, int, int, int, int], ...] = (
    (0, 14, 24, 58, 155),
    (270, 14, 24, 58, 155),
    (320, 145, 132, 168, 110),
    (360, 235, 185, 130, 35),
    (440, 255, 252, 240, 8),
    (1020, 255, 252, 240, 12),
    (1080, 230, 128, 72, 65),
    (1125, 78, 56, 112, 125),
    (1200, 14, 24, 58, 155),
    (1440, 14, 24, 58, 155),
)


def tr(text: str) -> str:
    return text.translate(_TW_TO_CN) if LANG_MODE == "zh_cn" else text


class BGMManager:
    """負責掃描 BGM 資料夾並以迴圈模式播放背景音樂。"""

    def __init__(self, folder: Path = BGM_DIR, volume: float = 0.5):
        self.folder = folder
        self.volume = max(0.0, min(1.0, float(volume)))
        self.enabled = False
        self.tracks: list[Path] = []
        self.index = -1
        self._init_mixer()
        self.reload_tracks()

    def _init_mixer(self):
        try:
            if not pygame.mixer.get_init():
                pygame.mixer.init()
            pygame.mixer.music.set_endevent(BGM_END_EVENT)
            self.enabled = True
        except pygame.error as exc:
            print(f"[警告] 音效裝置初始化失敗，BGM 已停用：{exc}")
            self.enabled = False

    def reload_tracks(self):
        target = resolve_bgm_dir(ASSET_DIR) if not self.folder.exists() else self.folder
        self.folder = target
        if not target.exists():
            self.tracks = []
            return
        self.tracks = sorted(
            p for p in target.iterdir()
            if p.is_file() and p.suffix.lower() in BGM_EXTS
        )

    def set_volume(self, volume: float):
        self.volume = max(0.0, min(1.0, float(volume)))
        if self.enabled:
            try:
                pygame.mixer.music.set_volume(self.volume)
            except pygame.error:
                pass

    def play_index(self, idx: int):
        if not self.enabled or not self.tracks:
            return
        self.index = idx % len(self.tracks)
        track = self.tracks[self.index]
        # 單曲時直接 loops=-1 迴圈；多曲時逐首播放並在 BGM_END_EVENT 循環。
        loops = -1 if len(self.tracks) == 1 else 0
        try:
            pygame.mixer.music.load(str(track))
            pygame.mixer.music.set_volume(self.volume)
            pygame.mixer.music.play(loops=loops)
        except pygame.error as exc:
            print(f"[警告] 無法播放 BGM {track.name}：{exc}")

    def start(self):
        if self.tracks and self.index < 0:
            self.play_index(0)

    def handle_end_event(self):
        if self.enabled and self.tracks:
            self.play_index(self.index + 1)


def sample_ambient_light(minutes: int) -> tuple[tuple[int, int, int], int]:
    m = minutes % 1440
    for i in range(len(_AMBIENT_KEYFRAMES) - 1):
        m0, r0, g0, b0, a0 = _AMBIENT_KEYFRAMES[i]
        m1, r1, g1, b1, a1 = _AMBIENT_KEYFRAMES[i + 1]
        if m0 <= m <= m1:
            t = 0.0 if m1 == m0 else (m - m0) / (m1 - m0)
            r = int(round(r0 + (r1 - r0) * t))
            g = int(round(g0 + (g1 - g0) * t))
            b = int(round(b0 + (b1 - b0) * t))
            a = int(round(a0 + (a1 - a0) * t))
            return (r, g, b), a
    return (255, 252, 240), 0


def make_light_cookie(radius: int, peak_alpha: int) -> pygame.Surface:
    size = radius * 2
    surf = pygame.Surface((size, size), pygame.SRCALPHA)
    for r in range(radius, 0, -2):
        ratio = r / radius
        falloff = (1.0 - ratio) ** 2.1
        a = int(round(peak_alpha * falloff))
        if a > 0:
            pygame.draw.circle(surf, (a, a, a, a), (radius, radius), r)
    return surf


class LightingSystem:
    def __init__(self, width: int, height: int):
        self.mask = pygame.Surface((width, height), pygame.SRCALPHA)
        self.player_cookie = make_light_cookie(170, 128)
        self.house_cookie = make_light_cookie(230, 148)

    def render(self, screen: pygame.Surface, minutes: int, cam_x: float, cam_y: float, player_pos: pygame.Vector2, house_rect: pygame.Rect):
        color, alpha = sample_ambient_light(minutes)
        darkness_ratio = max(0.0, min(1.0, alpha / 165.0))
        if alpha <= 2 and darkness_ratio <= 0.01:
            return

        self.mask.fill((color[0], color[1], color[2], alpha))

        p_strength = 0.45 + 0.55 * darkness_ratio
        p_cx = int(player_pos.x - cam_x)
        p_cy = int(player_pos.y - cam_y - 18)
        p_surf = self.player_cookie
        if p_strength < 0.99:
            p_surf = p_surf.copy()
            p_surf.set_alpha(int(255 * p_strength))
        self.mask.blit(p_surf, (p_cx - p_surf.get_width() // 2, p_cy - p_surf.get_height() // 2), special_flags=pygame.BLEND_RGBA_SUB)

        h_strength = max(0.0, (darkness_ratio - 0.15) / 0.85)
        if h_strength > 0.02:
            h_cx = int(house_rect.centerx - cam_x)
            h_cy = int(house_rect.bottom - cam_y - 16)
            h_surf = self.house_cookie.copy()
            h_surf.set_alpha(int(255 * min(1.0, h_strength)))
            self.mask.blit(h_surf, (h_cx - h_surf.get_width() // 2, h_cy - h_surf.get_height() // 2), special_flags=pygame.BLEND_RGBA_SUB)

        screen.blit(self.mask, (0, 0))


def draw_inv_panel(screen: pygame.Surface, rect: pygame.Rect):
    pygame.draw.rect(screen, (198, 198, 198), rect, border_radius=4)
    pygame.draw.line(screen, (255, 255, 255), rect.topleft, rect.topright, 3)
    pygame.draw.line(screen, (255, 255, 255), rect.topleft, rect.bottomleft, 3)
    pygame.draw.line(screen, (85, 85, 85), rect.bottomleft, rect.bottomright, 3)
    pygame.draw.line(screen, (85, 85, 85), rect.topright, rect.bottomright, 3)


def draw_inv_button(screen: pygame.Surface, rect: pygame.Rect, label: str, font: pygame.font.Font, hovered: bool = False, active: bool = False):
    if active:
        fill = (182, 174, 132)
    elif hovered:
        fill = (162, 162, 162)
    else:
        fill = (139, 139, 139)
    pygame.draw.rect(screen, fill, rect)
    pygame.draw.line(screen, (255, 255, 255), rect.topleft, rect.topright, 2)
    pygame.draw.line(screen, (255, 255, 255), rect.topleft, rect.bottomleft, 2)
    pygame.draw.line(screen, (55, 55, 55), rect.bottomleft, rect.bottomright, 2)
    pygame.draw.line(screen, (55, 55, 55), rect.topright, rect.bottomright, 2)
    if hovered or active:
        pygame.draw.rect(screen, (255, 240, 120), rect, width=2)
    txt = font.render(label, True, (30, 30, 30))
    screen.blit(txt, txt.get_rect(center=rect.center))


def get_house_world_rect() -> pygame.Rect:
    hx, hy = HOUSE_TILE_POS
    tw, th = HOUSE_TILE_SIZE
    return pygame.Rect(
        int(round(hx * TILE_SIZE)),
        int(round(hy * TILE_SIZE)),
        int(round(tw * TILE_SIZE)),
        int(round(th * TILE_SIZE)),
    )


def is_house_tile(gx: int, gy: int) -> bool:
    rect = get_house_world_rect()
    tile_rect = pygame.Rect(gx * TILE_SIZE, gy * TILE_SIZE, TILE_SIZE, TILE_SIZE)
    return rect.colliderect(tile_rect)


def fit_and_center_sprite(surf: pygame.Surface, box_w: int, box_h: int) -> pygame.Surface:
    canvas = pygame.Surface((box_w, box_h), pygame.SRCALPHA)
    bb = surf.get_bounding_rect(min_alpha=15)
    if bb.width <= 0 or bb.height <= 0:
        return canvas
    cropped = surf.subsurface(bb)
    scale = min((box_w - 4) / max(1, cropped.get_width()), (box_h - 4) / max(1, cropped.get_height()))
    scaled = pygame.transform.scale(
        cropped,
        (max(1, int(round(cropped.get_width() * scale))), max(1, int(round(cropped.get_height() * scale)))),
    )
    canvas.blit(scaled, ((box_w - scaled.get_width()) // 2, (box_h - scaled.get_height()) // 2))
    return canvas


@dataclass
class WorldProp:
    kind: str
    image: pygame.Surface
    x: float
    y: float
    collider: pygame.Rect

    @property
    def sort_y(self) -> float:
        return self.collider.bottom


@dataclass
class CropPlot:
    tilled: bool = False
    watered: bool = False
    crop_type: str | None = None
    growth: float = 0.0
    weed_type: str | None = None
    regrowing: bool = False
    growth_elapsed_seconds: float = 0.0
    regrow_elapsed_game_minutes: float = 0.0

    @property
    def is_mature(self) -> bool:
        return self.crop_type is not None and self.growth >= 100.0

    def restore_to_grass(self):
        self.tilled = False
        self.watered = False
        self.crop_type = None
        self.growth = 0.0
        self.weed_type = None
        self.regrowing = False
        self.growth_elapsed_seconds = 0.0
        self.regrow_elapsed_game_minutes = 0.0

    def clear_crop(self):
        self.crop_type = None
        self.growth = 0.0
        self.regrowing = False
        self.growth_elapsed_seconds = 0.0
        self.regrow_elapsed_game_minutes = 0.0

    def to_dict(self) -> dict:
        return {
            "tilled": self.tilled,
            "watered": self.watered,
            "crop_type": self.crop_type,
            "growth": self.growth,
            "weed_type": self.weed_type,
            "regrowing": self.regrowing,
            "growth_elapsed_seconds": self.growth_elapsed_seconds,
            "regrow_elapsed_game_minutes": self.regrow_elapsed_game_minutes,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "CropPlot":
        crop_type = data.get("crop_type")
        growth = max(0.0, min(100.0, float(data.get("growth", 0.0))))
        regrowing = bool(data.get("regrowing", False))
        old_elapsed = CROP_GROWTH_SECONDS.get(str(crop_type or "").lower(), 360) * growth / 100.0
        old_regrow_elapsed = REGROW_GAME_MINUTES * growth / 100.0 if regrowing else 0.0
        return cls(
            tilled=bool(data.get("tilled", False)),
            watered=bool(data.get("watered", False)),
            crop_type=crop_type,
            growth=growth,
            weed_type=data.get("weed_type"),
            regrowing=regrowing,
            growth_elapsed_seconds=max(0.0, float(data.get("growth_elapsed_seconds", old_elapsed))),
            regrow_elapsed_game_minutes=max(0.0, float(data.get("regrow_elapsed_game_minutes", old_regrow_elapsed))),
        )


@dataclass
class FloatingPopup:
    text: str
    x: float
    y: float
    color: tuple[int, int, int] = (255, 255, 255)
    life: float = 1.0

    def update(self, dt: float):
        self.y -= 28.0 * dt
        self.life -= dt


@dataclass
class ItemStack:
    item_id: str
    name: str
    count: int = 1
    color: tuple[int, int, int] = (200, 180, 120)
    category: str = "misc"
    short_label: str = ""
    extra: dict = field(default_factory=dict)

    def label(self) -> str:
        return tr(self.short_label or self.name[:2])

    def to_dict(self) -> dict:
        return {
            "item_id": self.item_id,
            "name": self.name,
            "count": self.count,
            "color": list(self.color),
            "category": self.category,
            "short_label": self.short_label,
            "extra": self.extra,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "ItemStack":
        col = data.get("color", [200, 180, 120])
        if not isinstance(col, (list, tuple)) or len(col) < 3:
            col = [200, 180, 120]
        return cls(
            item_id=str(data.get("item_id", "unknown")),
            name=str(data.get("name", "未知物品")),
            count=max(1, int(data.get("count", 1))),
            color=(int(col[0]), int(col[1]), int(col[2])),
            category=str(data.get("category", "misc")),
            short_label=str(data.get("short_label", "")),
            extra=dict(data.get("extra", {}) or {}),
        )


def _clone_one(stack: ItemStack, count: int = 1) -> ItemStack:
    return ItemStack(
        stack.item_id,
        stack.name,
        count,
        stack.color,
        stack.category,
        stack.short_label,
        dict(stack.extra),
    )


class InventorySystem:
    INV_COLS = 9
    INV_ROWS = 4
    HOTBAR_SLOTS = 9
    STACKABLE = ("seed", "crop", "misc")

    def __init__(self, item_icons: dict[str, pygame.Surface] | None = None):
        self.item_icons = item_icons or {}
        self.is_open = False
        self.hotbar: list[ItemStack | None] = [None] * self.HOTBAR_SLOTS
        self.selected_hotbar = 0
        self.gold = 0
        self.silver = 0
        self.copper = 0
        self.farming_level = 1
        self.farming_exp = 0
        self.main_grid: list[list[ItemStack | None]] = [
            [None] * self.INV_COLS for _ in range(self.INV_ROWS)
        ]
        self.cursor_item: ItemStack | None = None
        self._slot_rects: list[tuple[pygame.Rect, str, object]] = []
        self.reset_default_items()

    def reset_default_items(self):
        self.hotbar = [None] * self.HOTBAR_SLOTS
        self.main_grid = [[None] * self.INV_COLS for _ in range(self.INV_ROWS)]
        self.cursor_item = None
        self.selected_hotbar = 0
        self.gold = 0
        self.silver = 0
        self.copper = 0
        self.farming_level = 1
        self.farming_exp = 0
        self.hotbar[0] = ItemStack("hoe", "翻土鋤", 1, (165, 115, 65), "tool", "鋤")
        self.hotbar[1] = ItemStack("seed_wheat", "小麥種子", 12, (215, 195, 75), "seed", "種", {"crop": "wheat"})
        self.hotbar[2] = ItemStack("watering_can", "灑水壺", 1, (85, 165, 225), "tool", "灑")
        self.hotbar[3] = ItemStack("sickle", "鐮刀", 1, (195, 205, 215), "tool", "鐮")

    def add_farming_exp(self, amount: int) -> list[int]:
        if self.farming_level >= MAX_FARMING_LEVEL or amount <= 0:
            return []
        self.farming_exp += int(amount)
        level_ups: list[int] = []
        while self.farming_level < MAX_FARMING_LEVEL:
            required = farming_exp_required(self.farming_level)
            if self.farming_exp < required:
                break
            self.farming_exp -= required
            self.farming_level += 1
            level_ups.append(self.farming_level)
        if self.farming_level >= MAX_FARMING_LEVEL:
            self.farming_level = MAX_FARMING_LEVEL
            self.farming_exp = 0
        return level_ups

    def sort_by_name(self):
        merged: dict[str, ItemStack] = {}
        others: list[ItemStack] = []
        pool: list[ItemStack] = []

        for r in range(self.INV_ROWS):
            for c in range(self.INV_COLS):
                item = self.main_grid[r][c]
                if item is not None:
                    pool.append(item)
        if self.cursor_item is not None:
            pool.append(self.cursor_item)
            self.cursor_item = None

        for item in pool:
            if item.category in self.STACKABLE:
                if item.item_id in merged:
                    merged[item.item_id].count += item.count
                else:
                    merged[item.item_id] = _clone_one(item, item.count)
            else:
                others.append(item)

        sorted_items = sorted(
            list(merged.values()) + others,
            key=lambda it: (tr(it.name), it.item_id),
        )
        capacity = self.INV_ROWS * self.INV_COLS
        flat: list[ItemStack | None] = sorted_items[:capacity] + [None] * max(0, capacity - len(sorted_items))
        self.main_grid = [
            flat[r * self.INV_COLS : (r + 1) * self.INV_COLS]
            for r in range(self.INV_ROWS)
        ]
        for extra in sorted_items[capacity:]:
            self.add_item(extra)

    @property
    def active_item(self) -> ItemStack | None:
        return self.hotbar[self.selected_hotbar]

    def consume_active_one(self) -> bool:
        item = self.active_item
        if item is None or item.count <= 0:
            return False
        item.count -= 1
        if item.count <= 0:
            self.hotbar[self.selected_hotbar] = None
        return True

    def _all_slots(self):
        for i in range(self.HOTBAR_SLOTS):
            yield self.hotbar[i], ("hotbar", i)
        for r in range(self.INV_ROWS):
            for c in range(self.INV_COLS):
                yield self.main_grid[r][c], ("main", (r, c))

    def add_item(self, new_item: ItemStack) -> bool:
        if new_item.category in self.STACKABLE:
            for cur, _ in self._all_slots():
                if cur and cur.item_id == new_item.item_id:
                    cur.count += new_item.count
                    return True
        for i in range(self.HOTBAR_SLOTS):
            if self.hotbar[i] is None:
                self.hotbar[i] = new_item
                return True
        for r in range(self.INV_ROWS):
            for c in range(self.INV_COLS):
                if self.main_grid[r][c] is None:
                    self.main_grid[r][c] = new_item
                    return True
        return False

    def toggle(self):
        self.is_open = not self.is_open
        if not self.is_open and self.cursor_item is not None:
            if self.add_item(self.cursor_item):
                self.cursor_item = None

    def _get_slot(self, slot_type: str, ref: object) -> ItemStack | None:
        if slot_type == "hotbar":
            return self.hotbar[ref]  # type: ignore[index]
        r, c = ref  # type: ignore[misc]
        return self.main_grid[r][c]

    def _set_slot(self, slot_type: str, ref: object, item: ItemStack | None):
        if slot_type == "hotbar":
            self.hotbar[ref] = item  # type: ignore[index]
        else:
            r, c = ref  # type: ignore[misc]
            self.main_grid[r][c] = item

    def handle_click(self, pos: tuple[int, int], button: int, mod: int = 0) -> bool:
        if not self.is_open:
            return False
        for rect, slot_type, ref in self._slot_rects:
            if not rect.collidepoint(pos):
                continue
            cur = self._get_slot(slot_type, ref)
            shift = bool(mod & pygame.KMOD_SHIFT)
            if shift and button in (1, 3) and cur is not None and self.cursor_item is None:
                source = cur
                destinations = []
                if slot_type == "hotbar":
                    for rr in range(self.INV_ROWS):
                        for cc in range(self.INV_COLS):
                            if self.main_grid[rr][cc] is None:
                                destinations.append(("main", (rr, cc)))
                else:
                    for ii in range(self.HOTBAR_SLOTS):
                        if self.hotbar[ii] is None:
                            destinations.append(("hotbar", ii))
                if button == 3:
                    for st, rf in ([("main", (rr, cc)) for rr in range(self.INV_ROWS) for cc in range(self.INV_COLS)] if slot_type == "hotbar" else [("hotbar", ii) for ii in range(self.HOTBAR_SLOTS)]):
                        dst = self._get_slot(st, rf)
                        if dst is not None and dst.item_id == source.item_id and dst.category in self.STACKABLE:
                            dst.count += source.count
                            self._set_slot(slot_type, ref, None)
                            return True
                    if destinations:
                        self._set_slot(*destinations[0], source)
                        self._set_slot(slot_type, ref, None)
                else:
                    for st, rf in destinations:
                        if source.count <= 0:
                            break
                        self._set_slot(st, rf, _clone_one(source, 1))
                        source.count -= 1
                    if source.count <= 0:
                        self._set_slot(slot_type, ref, None)
                return True
            if button == 1:
                if self.cursor_item is None:
                    if cur is not None:
                        self.cursor_item = cur
                        self._set_slot(slot_type, ref, None)
                elif cur is None:
                    self._set_slot(slot_type, ref, self.cursor_item)
                    self.cursor_item = None
                elif cur.item_id == self.cursor_item.item_id and cur.category in self.STACKABLE:
                    cur.count += self.cursor_item.count
                    self.cursor_item = None
                else:
                    self._set_slot(slot_type, ref, self.cursor_item)
                    self.cursor_item = cur
            elif button == 3:
                if self.cursor_item is None and cur is not None:
                    if cur.count == 1:
                        self.cursor_item = cur
                        self._set_slot(slot_type, ref, None)
                    else:
                        half = max(1, cur.count // 2)
                        self.cursor_item = _clone_one(cur, half)
                        cur.count -= half
                elif self.cursor_item is not None:
                    if cur is None:
                        self._set_slot(slot_type, ref, _clone_one(self.cursor_item, 1))
                        self.cursor_item.count -= 1
                        if self.cursor_item.count <= 0:
                            self.cursor_item = None
                    elif cur.item_id == self.cursor_item.item_id and cur.category in self.STACKABLE:
                        cur.count += 1
                        self.cursor_item.count -= 1
                        if self.cursor_item.count <= 0:
                            self.cursor_item = None
            return True
        return True

    def _draw_item_visual(self, screen: pygame.Surface, rect: pygame.Rect, item: ItemStack, font: pygame.font.Font, small_font: pygame.font.Font, draw_count: bool = True):
        icon = self.item_icons.get(item.item_id)
        if icon is not None:
            side = max(12, min(rect.width - 8, rect.height - 8))
            centered = fit_and_center_sprite(icon, side, side)
            screen.blit(centered, centered.get_rect(center=rect.center))
        else:
            inner = pygame.Rect(0, 0, max(8, rect.width - 14), max(8, rect.height - 14))
            inner.center = rect.center
            pygame.draw.rect(screen, item.color, inner, border_radius=4)
            pygame.draw.rect(screen, (35, 35, 35), inner, width=2, border_radius=4)
            lbl = font.render(item.label(), True, (25, 25, 25))
            screen.blit(lbl, lbl.get_rect(center=inner.center))
        if draw_count and item.count > 1:
            count_font = pygame.font.SysFont(None, max(18, small_font.get_height() + 4), bold=True)
            cnt = count_font.render(str(item.count), True, (255, 255, 255))
            pos = (rect.right - cnt.get_width() - 3, rect.bottom - cnt.get_height() - 1)
            outline = count_font.render(str(item.count), True, (10, 10, 10))
            for ox, oy in ((-2, 0), (2, 0), (0, -2), (0, 2), (-1, -1), (1, 1), (-1, 1), (1, -1)):
                screen.blit(outline, (pos[0] + ox, pos[1] + oy))
            screen.blit(cnt, pos)

    def _draw_slot(self, screen: pygame.Surface, rect: pygame.Rect, item: ItemStack | None, font: pygame.font.Font, small_font: pygame.font.Font, hint: str = "", selected: bool = False, hovered: bool = False):
        pygame.draw.rect(screen, (139, 139, 139), rect)
        pygame.draw.line(screen, (55, 55, 55), rect.topleft, rect.topright, 2)
        pygame.draw.line(screen, (55, 55, 55), rect.topleft, rect.bottomleft, 2)
        pygame.draw.line(screen, (255, 255, 255), rect.bottomleft, rect.bottomright, 2)
        pygame.draw.line(screen, (255, 255, 255), rect.topright, rect.bottomright, 2)
        if item is None and hint:
            h_surf = small_font.render(hint, True, (85, 85, 85))
            screen.blit(h_surf, h_surf.get_rect(center=rect.center))
        elif item is not None:
            self._draw_item_visual(screen, rect, item, font, small_font)
        if selected:
            pygame.draw.rect(screen, (255, 240, 120), rect.inflate(4, 4), width=3)
        elif hovered:
            pygame.draw.rect(screen, (220, 245, 255), rect, width=2)

    def draw_hotbar(self, screen: pygame.Surface, font: pygame.font.Font, small_font: pygame.font.Font):
        slot_size, gap = 48, 4
        total_w = self.HOTBAR_SLOTS * slot_size + (self.HOTBAR_SLOTS - 1) * gap + 12
        total_h = slot_size + 12
        bar_x = (SCREEN_WIDTH - total_w) // 2
        bar_y = SCREEN_HEIGHT - total_h - 14
        pygame.draw.rect(screen, (60, 60, 60), (bar_x, bar_y, total_w, total_h), border_radius=4)
        pygame.draw.rect(screen, (25, 25, 25), (bar_x, bar_y, total_w, total_h), width=2, border_radius=4)
        mouse_pos = pygame.mouse.get_pos()
        for i in range(self.HOTBAR_SLOTS):
            rect = pygame.Rect(bar_x + 6 + i * (slot_size + gap), bar_y + 6, slot_size, slot_size)
            self._draw_slot(screen, rect, self.hotbar[i], font, small_font, "", i == self.selected_hotbar, rect.collidepoint(mouse_pos))

    def draw_inventory_modal(self, screen: pygame.Surface, player_pos: pygame.Vector2, stamina: float, max_stamina: float, day: int, font: pygame.font.Font, small_font: pygame.font.Font, currency_icons: dict[str, pygame.Surface] | None = None):
        if not self.is_open:
            return
        self._slot_rects = []
        dim = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT), pygame.SRCALPHA)
        dim.fill((0, 0, 0, 140))
        screen.blit(dim, (0, 0))

        panel_w, panel_h = 780, 460
        px, py = (SCREEN_WIDTH - panel_w) // 2, (SCREEN_HEIGHT - panel_h) // 2
        panel = pygame.Rect(px, py, panel_w, panel_h)
        draw_inv_panel(screen, panel)
        screen.blit(font.render(tr("背包"), True, (35, 35, 35)), (px + 18, py + 12))

        status_rect = pygame.Rect(px + 20, py + 52, 205, 300)
        pygame.draw.rect(screen, (172, 172, 172), status_rect)
        pygame.draw.rect(screen, (110, 110, 110), status_rect, width=2)
        screen.blit(font.render(tr("角色狀態"), True, (35, 35, 35)), (status_rect.x + 12, status_rect.y + 10))

        for label, val, maximum, y, col in (
            ("生命值", 100, 100, status_rect.y + 48, (205, 75, 75)),
            ("體力值", int(stamina), int(max_stamina), status_rect.y + 98, (90, 175, 95)),
        ):
            screen.blit(small_font.render(f"{tr(label)}  {val}/{maximum}", True, (35, 35, 35)), (status_rect.x + 12, y))
            bar = pygame.Rect(status_rect.x + 12, y + 21, status_rect.width - 24, 13)
            pygame.draw.rect(screen, (75, 75, 75), bar, border_radius=3)
            ratio = 0.0 if maximum <= 0 else max(0.0, min(1.0, val / maximum))
            if ratio > 0:
                pygame.draw.rect(screen, col, (bar.x, bar.y, int(bar.width * ratio), bar.height), border_radius=3)
            pygame.draw.rect(screen, (45, 45, 45), bar, width=1, border_radius=3)

        for idx, (label, value) in enumerate((("天數", tr(f"第 {day} 天")),)):
            y = status_rect.y + 162 + idx * 30
            screen.blit(small_font.render(tr(label), True, (55, 55, 55)), (status_rect.x + 12, y))
            screen.blit(small_font.render(value, True, (35, 35, 35)), (status_rect.x + 76, y))

        currency_icons = currency_icons or {}
        for idx, (key, label, amount) in enumerate((
            ("gold", "金", self.gold), ("silver", "銀", self.silver), ("copper", "銅", self.copper)
        )):
            cy = status_rect.y + 238 + idx * 19
            icon = currency_icons.get(key)
            if icon:
                screen.blit(icon, (status_rect.x + 12, cy - 1))
            screen.blit(small_font.render(f"{label}幣", True, (45, 45, 45)), (status_rect.x + 38, cy))
            screen.blit(small_font.render(f"{amount:,}", True, (35, 35, 35)), (status_rect.x + 92, cy))

        slot_sz, gap = 46, 5
        grid_x, grid_y = px + 245, py + 82
        mouse_pos = pygame.mouse.get_pos()
        hovered_item: ItemStack | None = None

        screen.blit(small_font.render(tr("物品欄"), True, (45, 45, 45)), (grid_x, grid_y - 22))
        for r in range(self.INV_ROWS):
            for c in range(self.INV_COLS):
                sr = pygame.Rect(grid_x + c * (slot_sz + gap), grid_y + r * (slot_sz + gap), slot_sz, slot_sz)
                self._slot_rects.append((sr, "main", (r, c)))
                item = self.main_grid[r][c]
                hov = sr.collidepoint(mouse_pos)
                if hov and item:
                    hovered_item = item
                self._draw_slot(screen, sr, item, font, small_font, hovered=hov)

        hb_y = grid_y + self.INV_ROWS * (slot_sz + gap) + 25
        screen.blit(small_font.render(tr("工具欄"), True, (45, 45, 45)), (grid_x, hb_y - 22))
        for c in range(self.HOTBAR_SLOTS):
            hr = pygame.Rect(grid_x + c * (slot_sz + gap), hb_y, slot_sz, slot_sz)
            self._slot_rects.append((hr, "hotbar", c))
            item = self.hotbar[c]
            hov = hr.collidepoint(mouse_pos)
            if hov and item:
                hovered_item = item
            self._draw_slot(screen, hr, item, font, small_font, "", c == self.selected_hotbar, hov)

        exp_area = pygame.Rect(grid_x, hb_y + slot_sz + 14, (slot_sz + gap) * self.HOTBAR_SLOTS - gap, 54)
        pygame.draw.rect(screen, (178, 178, 178), exp_area, border_radius=3)
        pygame.draw.rect(screen, (95, 95, 95), exp_area, width=2, border_radius=3)
        if self.farming_level >= MAX_FARMING_LEVEL:
            level_text = f"耕作 Lv.{MAX_FARMING_LEVEL}  MAX"
            exp_text = "MAX"
            ratio = 1.0
        else:
            required_exp = farming_exp_required(self.farming_level)
            remaining_exp = max(0, required_exp - self.farming_exp)
            level_text = f"耕作 Lv.{self.farming_level}"
            exp_text = f"EXP {self.farming_exp:,} / {required_exp:,}    還差 {remaining_exp:,}"
            ratio = max(0.0, min(1.0, self.farming_exp / max(1, required_exp)))
        level_surf = small_font.render(tr(level_text), True, (35, 35, 35))
        exp_surf = small_font.render(tr(exp_text), True, (35, 35, 35))
        screen.blit(level_surf, (exp_area.x + 10, exp_area.y + 5))
        screen.blit(exp_surf, (exp_area.right - exp_surf.get_width() - 10, exp_area.y + 5))
        exp_bar = pygame.Rect(exp_area.x + 10, exp_area.y + 29, exp_area.width - 20, 14)
        pygame.draw.rect(screen, (70, 70, 70), exp_bar, border_radius=3)
        if ratio > 0:
            pygame.draw.rect(screen, (105, 190, 95), (exp_bar.x, exp_bar.y, int(exp_bar.width * ratio), exp_bar.height), border_radius=3)
        pygame.draw.rect(screen, (40, 40, 40), exp_bar, width=1, border_radius=3)

        if hovered_item and self.cursor_item is None:
            tip_font = get_font(max(13, small_font.get_height() - 1))
            tip_font.set_bold(True)
            label_str = tr(hovered_item.name)
            ts = tip_font.render(label_str, True, (255, 255, 255))
            outline = tip_font.render(label_str, True, (15, 15, 15))
            tx, ty = mouse_pos[0] + 14, mouse_pos[1] + 14
            for ox, oy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                screen.blit(outline, (tx + ox, ty + oy))
            screen.blit(ts, (tx, ty))

        if self.cursor_item is not None:
            hold = pygame.Rect(0, 0, slot_sz - 6, slot_sz - 6)
            hold.center = mouse_pos
            self._draw_item_visual(screen, hold, self.cursor_item, font, small_font)

    def to_dict(self) -> dict:
        return {
            "selected_hotbar": self.selected_hotbar,
            "gold": self.gold,
            "silver": self.silver,
            "copper": self.copper,
            "farming_level": self.farming_level,
            "farming_exp": self.farming_exp,
            "hotbar": [it.to_dict() if it else None for it in self.hotbar],
            "main_grid": [[it.to_dict() if it else None for it in row] for row in self.main_grid],
        }

    def load_from_dict(self, data: dict):
        if not isinstance(data, dict):
            return
        self.reset_default_items()
        self.selected_hotbar = int(data.get("selected_hotbar", 0)) % self.HOTBAR_SLOTS
        self.gold = max(0, int(data.get("gold", 0)))
        self.silver = max(0, int(data.get("silver", 0)))
        self.copper = max(0, int(data.get("copper", 0)))
        self.farming_level = max(1, min(MAX_FARMING_LEVEL, int(data.get("farming_level", 1))))
        self.farming_exp = max(0, int(data.get("farming_exp", 0)))
        if self.farming_level >= MAX_FARMING_LEVEL:
            self.farming_exp = 0
        for i, raw in enumerate(data.get("hotbar", [])[: self.HOTBAR_SLOTS]):
            self.hotbar[i] = ItemStack.from_dict(raw) if isinstance(raw, dict) else None
        for r, row in enumerate(data.get("main_grid", [])[: self.INV_ROWS]):
            if isinstance(row, list):
                for c, raw in enumerate(row[: self.INV_COLS]):
                    self.main_grid[r][c] = ItemStack.from_dict(raw) if isinstance(raw, dict) else None


@dataclass
class SaveEntry:
    path: Path
    day: int
    minutes: int
    saved_at: str


def list_save_entries() -> list[SaveEntry]:
    SAVES_DIR.mkdir(parents=True, exist_ok=True)
    files = list(SAVES_DIR.glob("*.json"))
    if SAVE_PATH.exists():
        files.append(SAVE_PATH)

    entries: list[SaveEntry] = []
    seen: set[Path] = set()
    for p in files:
        rp = p.resolve()
        if rp in seen or not p.exists():
            continue
        seen.add(rp)
        day, minutes, saved_at = 1, 360, ""
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
            day = int(data.get("day", 1))
            minutes = int(data.get("minutes", 360))
            saved_at = str(data.get("saved_at", ""))
        except Exception:
            pass
        if not saved_at:
            saved_at = datetime.fromtimestamp(p.stat().st_mtime).strftime("%m/%d %H:%M")
        entries.append(SaveEntry(path=p, day=day, minutes=minutes, saved_at=saved_at))

    entries.sort(key=lambda e: e.path.stat().st_mtime if e.path.exists() else 0.0, reverse=True)
    return entries


class PauseMenu:
    MIN_BRIGHTNESS = 0.4
    MAX_BRIGHTNESS = 1.4

    def __init__(self):
        self.is_open = False
        self.tab = "main"
        self.status_message = ""
        self.scroll_offset = 0
        saved_settings = load_game_settings()
        self.brightness = float(saved_settings["brightness"])
        self.quick_growth = bool(saved_settings["quick_growth"])
        self.bgm_volume = float(saved_settings["bgm_volume"])
        self.dragging_brightness = False
        self.dragging_bgm = False
        self._brightness_track: pygame.Rect | None = None
        self._bgm_track: pygame.Rect | None = None
        self._buttons: list[tuple[pygame.Rect, tuple[str, object]]] = []

    def open(self):
        self.is_open = True
        self.tab = "main"
        self.status_message = ""
        self.scroll_offset = 0
        self.dragging_brightness = False
        self.dragging_bgm = False

    def close(self):
        self.is_open = False
        self.dragging_brightness = False
        self.dragging_bgm = False

    def handle_scroll(self, delta_y: int, entries_count: int):
        if not self.is_open or self.tab != "saves":
            return
        max_scroll = max(0, entries_count - 4)
        self.scroll_offset = max(0, min(max_scroll, self.scroll_offset - delta_y))

    def _update_brightness_from_x(self, mx: int) -> bool:
        track = self._brightness_track
        if track is None or track.width <= 0:
            return False
        ratio = max(0.0, min(1.0, (mx - track.x) / track.width))
        val = self.MIN_BRIGHTNESS + ratio * (self.MAX_BRIGHTNESS - self.MIN_BRIGHTNESS)
        self.brightness = round(val, 2)
        return True

    def _update_bgm_from_x(self, mx: int) -> bool:
        track = self._bgm_track
        if track is None or track.width <= 0:
            return False
        ratio = max(0.0, min(1.0, (mx - track.x) / track.width))
        self.bgm_volume = round(ratio, 2)
        return True

    def handle_motion(self, pos: tuple[int, int]) -> str | None:
        if not (self.is_open and self.tab == "settings"):
            return None
        if self.dragging_brightness and self._update_brightness_from_x(pos[0]):
            return "brightness_changed"
        if self.dragging_bgm and self._update_bgm_from_x(pos[0]):
            return "bgm_changed"
        return None

    def handle_mouseup(self, button: int):
        if button == 1:
            self.dragging_brightness = False
            self.dragging_bgm = False

    def handle_click(self, pos: tuple[int, int], button: int) -> tuple[str, object] | None:
        if not self.is_open or button != 1:
            return None
        if self.tab == "settings":
            if self._brightness_track is not None and self._brightness_track.inflate(16, 20).collidepoint(pos):
                self.dragging_brightness = True
                self._update_brightness_from_x(pos[0])
                return ("brightness_changed", self.brightness)
            if self._bgm_track is not None and self._bgm_track.inflate(16, 20).collidepoint(pos):
                self.dragging_bgm = True
                self._update_bgm_from_x(pos[0])
                return ("bgm_changed", self.bgm_volume)
        for rect, payload in self._buttons:
            if rect.collidepoint(pos):
                return payload
        return None

    def _draw_slider_row(
        self,
        screen: pygame.Surface,
        row: pygame.Rect,
        label: str,
        pct_text: str,
        ratio: float,
        dragging: bool,
        mouse_pos: tuple[int, int],
        font: pygame.font.Font,
    ) -> pygame.Rect:
        pygame.draw.rect(screen, (139, 139, 139), row)
        pygame.draw.rect(screen, (95, 95, 95), row, width=1)
        lbl = font.render(tr(label), True, (25, 25, 25))
        pct_lbl = font.render(pct_text, True, (25, 25, 25))
        screen.blit(lbl, (row.x + 16, row.y + 8))
        screen.blit(pct_lbl, (row.right - pct_lbl.get_width() - 16, row.y + 8))

        track = pygame.Rect(row.x + 18, row.y + 42, row.width - 36, 10)
        pygame.draw.rect(screen, (72, 72, 72), track, border_radius=3)
        clamped = max(0.0, min(1.0, ratio))
        fill_w = int(round(track.width * clamped))
        if fill_w > 0:
            pygame.draw.rect(screen, (235, 210, 110), (track.x, track.y, fill_w, track.height), border_radius=3)
        pygame.draw.rect(screen, (40, 40, 40), track, width=1, border_radius=3)

        knob = pygame.Rect(track.x + fill_w - 9, track.centery - 12, 18, 24)
        knob_col = (255, 240, 140) if (dragging or knob.inflate(8, 8).collidepoint(mouse_pos)) else (225, 225, 225)
        pygame.draw.rect(screen, knob_col, knob, border_radius=3)
        pygame.draw.rect(screen, (35, 35, 35), knob, width=2, border_radius=3)
        return track

    def draw(self, screen: pygame.Surface, day: int, minutes: int, show_grid: bool, entries: list[SaveEntry], font: pygame.font.Font, small_font: pygame.font.Font):
        if not self.is_open:
            return
        self._buttons = []
        self._brightness_track = None
        self._bgm_track = None
        dim = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT), pygame.SRCALPHA)
        dim.fill((0, 0, 0, 120 if self.tab == "settings" else 155))
        screen.blit(dim, (0, 0))

        panel_w, panel_h = 640, 496
        px = (SCREEN_WIDTH - panel_w) // 2 + (240 if self.tab == "settings" else 0)
        px = max(16, min(SCREEN_WIDTH - panel_w - 16, px))
        py = (SCREEN_HEIGHT - panel_h) // 2
        panel = pygame.Rect(px, py, panel_w, panel_h)
        draw_inv_panel(screen, panel)

        header = pygame.Rect(px + 18, py + 14, panel_w - 36, 40)
        pygame.draw.rect(screen, (172, 172, 172), header)
        pygame.draw.rect(screen, (110, 110, 110), header, width=2)
        title = font.render(tr("遊戲暫停"), True, (30, 30, 30))
        screen.blit(title, title.get_rect(center=header.center))

        mouse_pos = pygame.mouse.get_pos()

        tab_w, tab_h, tab_gap = 136, 34, 8
        tab_y = py + 64
        for idx, (tab_id, tab_lbl) in enumerate((
            ("main", "主選單"),
            ("saves", "存檔管理"),
            ("settings", "設定"),
            ("help", "操作說明"),
        )):
            tr_rect = pygame.Rect(px + 24 + idx * (tab_w + tab_gap), tab_y, tab_w, tab_h)
            self._buttons.append((tr_rect, ("tab", tab_id)))
            draw_inv_button(screen, tr_rect, tr(tab_lbl), small_font, tr_rect.collidepoint(mouse_pos), active=(self.tab == tab_id))

        body = pygame.Rect(px + 24, py + 108, panel_w - 48, panel_h - 156)
        pygame.draw.rect(screen, (172, 172, 172), body)
        pygame.draw.rect(screen, (110, 110, 110), body, width=2)

        if self.tab == "main":
            info = font.render(
                tr(f"第 {day} 天") + f"  {(minutes // 60) % 24:02d}:{minutes % 60:02d}",
                True,
                (35, 35, 35),
            )
            screen.blit(info, info.get_rect(centerx=body.centerx, y=body.y + 22))

            btn_w, btn_h, gap = 280, 44, 12
            start_y = body.y + 64
            for idx, (action, label) in enumerate((
                ("resume", "繼續遊戲"),
                ("save_new", "新增存檔"),
                ("quit", "離開遊戲"),
            )):
                br = pygame.Rect(body.centerx - btn_w // 2, start_y + idx * (btn_h + gap), btn_w, btn_h)
                self._buttons.append((br, (action, None)))
                draw_inv_button(screen, br, tr(label), font, br.collidepoint(mouse_pos))

        elif self.tab == "help":
            help_rows = (
                ("W / A / S / D", "上下左右移動"),
                ("方向鍵", "上下左右移動"),
                ("SHIFT", "配合 R 可重置農場；SHIFT 單獨不會加速"),
                ("F", "與商人交易／互動"),
                ("F2", "繁體中文／簡體中文切換"),
                ("B", "開啟／關閉背包"),
                ("ESC", "開啟／關閉暫停選單或返回"),
                ("滑鼠左鍵", "選取、確認、使用物品／操作農田"),
                ("滑鼠右鍵", "右鍵互動／取消或收回（依介面而定）"),
                ("滑鼠滾輪", "切換快捷欄；存檔列表中可捲動"),
            )
            row_y = body.y + 12
            row_h = 31
            for key_name, description in help_rows:
                key_surf = small_font.render(tr(key_name), True, (25, 25, 25))
                desc_surf = small_font.render(tr(description), True, (35, 35, 35))
                screen.blit(key_surf, (body.x + 18, row_y + 5))
                screen.blit(desc_surf, (body.x + 190, row_y + 5))
                pygame.draw.line(screen, (125, 125, 125), (body.x + 12, row_y + row_h), (body.right - 12, row_y + row_h), 1)
                row_y += row_h

        elif self.tab == "saves":
            max_scroll = max(0, len(entries) - 4)
            self.scroll_offset = max(0, min(max_scroll, self.scroll_offset))
            visible = entries[self.scroll_offset : self.scroll_offset + 4]

            if not visible:
                empty = font.render(tr("目前沒有存檔"), True, (65, 65, 65))
                screen.blit(empty, empty.get_rect(center=body.center))
            else:
                row_h, row_gap = 56, 8
                for i, entry in enumerate(visible):
                    ry = body.y + 10 + i * (row_h + row_gap)
                    row_rect = pygame.Rect(body.x + 12, ry, body.width - 24, row_h)
                    pygame.draw.rect(screen, (139, 139, 139), row_rect)
                    pygame.draw.rect(screen, (95, 95, 95), row_rect, width=1)

                    line1 = small_font.render(
                        f"{entry.path.stem}  |  " + tr(f"第 {entry.day} 天") + f" {(entry.minutes // 60) % 24:02d}:{entry.minutes % 60:02d}",
                        True,
                        (25, 25, 25),
                    )
                    line2 = small_font.render(entry.saved_at, True, (65, 65, 65))
                    screen.blit(line1, (row_rect.x + 10, row_rect.y + 8))
                    screen.blit(line2, (row_rect.x + 10, row_rect.y + 30))

                    load_btn = pygame.Rect(row_rect.right - 166, row_rect.y + 10, 74, 36)
                    del_btn = pygame.Rect(row_rect.right - 84, row_rect.y + 10, 74, 36)
                    self._buttons.append((load_btn, ("load_path", entry.path)))
                    self._buttons.append((del_btn, ("delete_path", entry.path)))
                    draw_inv_button(screen, load_btn, tr("載入"), small_font, load_btn.collidepoint(mouse_pos))
                    draw_inv_button(screen, del_btn, tr("刪除"), small_font, del_btn.collidepoint(mouse_pos))

                if len(entries) > 4:
                    hint = small_font.render(f"{self.scroll_offset + 1}~{min(len(entries), self.scroll_offset + 4)} / {len(entries)} (滾輪捲動)", True, (55, 55, 55))
                    screen.blit(hint, (body.x + 14, body.bottom - 24))

        elif self.tab == "settings":
            row = pygame.Rect(body.x + 18, body.y + 14, body.width - 36, 52)
            pygame.draw.rect(screen, (139, 139, 139), row)
            pygame.draw.rect(screen, (95, 95, 95), row, width=1)
            lbl = font.render(tr("網格顯示"), True, (25, 25, 25))
            screen.blit(lbl, (row.x + 16, row.centery - lbl.get_height() // 2))
            toggle_btn = pygame.Rect(row.right - 130, row.y + 8, 112, 36)
            self._buttons.append((toggle_btn, ("toggle_grid", None)))
            draw_inv_button(screen, toggle_btn, tr("開啟") if show_grid else tr("關閉"), font, toggle_btn.collidepoint(mouse_pos), active=show_grid)

            b_row = pygame.Rect(body.x + 18, body.y + 76, body.width - 36, 68)
            b_ratio = (self.brightness - self.MIN_BRIGHTNESS) / (self.MAX_BRIGHTNESS - self.MIN_BRIGHTNESS)
            self._brightness_track = self._draw_slider_row(
                screen, b_row, "遊戲亮度", f"{int(round(self.brightness * 100))}%", b_ratio, self.dragging_brightness, mouse_pos, font
            )

            v_row = pygame.Rect(body.x + 18, body.y + 154, body.width - 36, 68)
            self._bgm_track = self._draw_slider_row(
                screen, v_row, "BGM 音量", f"{int(round(self.bgm_volume * 100))}%", self.bgm_volume, self.dragging_bgm, mouse_pos, font
            )

            q_row = pygame.Rect(body.x + 18, body.y + 232, body.width - 36, 52)
            pygame.draw.rect(screen, (139, 139, 139), q_row)
            pygame.draw.rect(screen, (95, 95, 95), q_row, width=1)
            q_lbl = font.render(tr("測試用快速生長"), True, (25, 25, 25))
            screen.blit(q_lbl, (q_row.x + 16, q_row.centery - q_lbl.get_height() // 2))
            q_btn = pygame.Rect(q_row.right - 130, q_row.y + 8, 112, 36)
            self._buttons.append((q_btn, ("toggle_quick_growth", None)))
            draw_inv_button(screen, q_btn, tr("開啟") if self.quick_growth else tr("關閉"), font, q_btn.collidepoint(mouse_pos), active=self.quick_growth)

        if self.status_message:
            msg = small_font.render(self.status_message, True, (40, 95, 45))
            screen.blit(msg, msg.get_rect(centerx=panel.centerx, y=panel.bottom - 28))


class FarmGrid:
    def __init__(self, cols: int, rows: int, tile_size: int, grass_surf: pygame.Surface, farm_surf: pygame.Surface | None = None, border_margin: int = BORDER_MARGIN_TILES, plant_sprites: dict | None = None):
        self.cols, self.rows, self.tile_size, self.border_margin = cols, rows, tile_size, border_margin
        self.plant_sprites = plant_sprites or {"weeds": {}, "stages": {}, "icons": {}}
        self.plots = [[CropPlot() for _ in range(cols)] for _ in range(rows)]

        base_grass = pygame.transform.scale(grass_surf, (tile_size, tile_size))
        self.grass_tiles = [pygame.transform.rotate(base_grass, r) for r in (0, 90, 180, 270)]
        self.tilled_tile = pygame.transform.scale(farm_surf.convert_alpha(), (tile_size, tile_size)) if farm_surf else self._make_tilled(tile_size)

        self.wet_overlay = pygame.Surface((tile_size, tile_size), pygame.SRCALPHA)
        self.wet_overlay.fill((25, 55, 85, 75))
        self.border_overlay = pygame.Surface((tile_size, tile_size), pygame.SRCALPHA)
        self.border_overlay.fill((255, 70, 70, 55))

    @staticmethod
    def _make_tilled(size: int) -> pygame.Surface:
        surf = pygame.Surface((size, size))
        surf.fill((118, 76, 45))
        pygame.draw.rect(surf, (92, 56, 31), (0, 0, size, size), width=2)
        for y in range(max(8, size // 4), size - 3, max(8, size // 4)):
            pygame.draw.line(surf, (82, 48, 26), (5, y), (size - 6, y), width=2)
        return surf

    def reset(self):
        self.plots = [[CropPlot() for _ in range(self.cols)] for _ in range(self.rows)]

    def spawn_random_weeds(self, count: int = INITIAL_WEED_COUNT, rng: random.Random | None = None):
        r = rng or random
        candidates = [
            (gx, gy)
            for gy in range(self.rows)
            for gx in range(self.cols)
            if not self.is_border_tile(gx, gy)
            and not is_house_tile(gx, gy)
            and not self.plots[gy][gx].tilled
            and self.plots[gy][gx].crop_type is None
            and self.plots[gy][gx].weed_type is None
        ]
        r.shuffle(candidates)
        for gx, gy in candidates[: max(0, count)]:
            self.plots[gy][gx].weed_type = r.choice(WEED_TYPES)

    def is_border_tile(self, gx: int, gy: int) -> bool:
        m = self.border_margin
        return not (m <= gx < self.cols - m and m <= gy < self.rows - m)

    def world_to_grid_or_none(self, wx: float, wy: float) -> tuple[int, int] | None:
        if 0 <= wx < self.cols * self.tile_size and 0 <= wy < self.rows * self.tile_size:
            return int(wx // self.tile_size), int(wy // self.tile_size)
        return None

    def update_growth(self, dt: float, game_minutes_per_real_sec: float = GAME_MINUTES_PER_REAL_SEC, quick_growth: bool = False):
        multiplier = QUICK_GROWTH_MULTIPLIER if quick_growth else 1.0
        for row in self.plots:
            for plot in row:
                if not (plot.tilled and plot.crop_type and plot.watered) or plot.growth >= 100.0:
                    continue
                if is_regrow_crop(plot.crop_type) and plot.regrowing:
                    plot.regrow_elapsed_game_minutes += dt * game_minutes_per_real_sec * multiplier
                    plot.growth = min(100.0, 100.0 * plot.regrow_elapsed_game_minutes / REGROW_GAME_MINUTES)
                else:
                    total_seconds = CROP_GROWTH_SECONDS.get(str(plot.crop_type).lower(), 360)
                    plot.growth_elapsed_seconds += dt * multiplier
                    plot.growth = min(100.0, 100.0 * plot.growth_elapsed_seconds / total_seconds)

    def advance_day_crops(self):
        for row in self.plots:
            for plot in row:
                if plot.tilled:
                    plot.watered = False
        self.spawn_random_weeds(DAILY_WEED_SPAWN_COUNT)

    def _draw_crop(self, screen: pygame.Surface, plot: CropPlot, sx: int, sy: int):
        stages = self.plant_sprites.get("stages", {}).get(plot.crop_type or "")
        if not stages:
            return
        if plot.growth >= 100.0 and "harvest" in stages:
            surf = stages["harvest"]
        elif plot.regrowing and "regrow" in stages:
            surf = stages["regrow"]
        else:
            key = "s1" if plot.growth < 25 else "s2" if plot.growth < 50 else "s3" if plot.growth < 75 else "s4"
            surf = stages.get(key) or stages.get("s2") or next(iter(stages.values()))
        screen.blit(surf, surf.get_rect(center=(sx + self.tile_size // 2, sy + self.tile_size // 2)))

    def draw(self, screen: pygame.Surface, cam_x: float, cam_y: float, show_grid: bool, hover_cell: tuple[int, int] | None = None, show_border_tint: bool = False):
        sc = max(0, int(cam_x // self.tile_size))
        ec = min(self.cols - 1, int((cam_x + SCREEN_WIDTH) // self.tile_size))
        sr = max(0, int(cam_y // self.tile_size))
        er = min(self.rows - 1, int((cam_y + SCREEN_HEIGHT) // self.tile_size))
        weeds = self.plant_sprites.get("weeds", {})

        for gy in range(sr, er + 1):
            for gx in range(sc, ec + 1):
                sx = gx * self.tile_size - int(cam_x)
                sy = gy * self.tile_size - int(cam_y)
                plot = self.plots[gy][gx]
                if plot.tilled:
                    screen.blit(self.tilled_tile, (sx, sy))
                    if plot.watered:
                        screen.blit(self.wet_overlay, (sx, sy))
                else:
                    rot = ((gx * 73856093) ^ (gy * 19349663) ^ (SEED or 0)) & 3 if SEED else (gy * 2 + gx) % 4
                    screen.blit(self.grass_tiles[rot], (sx, sy))
                if show_border_tint and self.is_border_tile(gx, gy):
                    screen.blit(self.border_overlay, (sx, sy))
                if plot.weed_type and not plot.tilled and plot.crop_type is None and not is_house_tile(gx, gy):
                    ws = weeds.get(plot.weed_type)
                    if ws:
                        screen.blit(ws, ws.get_rect(center=(sx + self.tile_size // 2, sy + self.tile_size // 2)))
                if plot.crop_type:
                    self._draw_crop(screen, plot, sx, sy)
                if show_grid:
                    pygame.draw.rect(screen, (220, 220, 220), (sx, sy, self.tile_size, self.tile_size), width=1)

        if hover_cell:
            hx, hy = hover_cell
            if 0 <= hx < self.cols and 0 <= hy < self.rows:
                blocked = self.is_border_tile(hx, hy) or is_house_tile(hx, hy)
                color = (255, 110, 110) if blocked else (255, 235, 110)
                pygame.draw.rect(screen, color, (hx * self.tile_size - int(cam_x), hy * self.tile_size - int(cam_y), self.tile_size, self.tile_size), width=3)

    def to_dict(self) -> list[list[dict]]:
        return [[p.to_dict() for p in row] for row in self.plots]

    def load_from_dict(self, data: list[list[dict]]):
        self.reset()
        if not isinstance(data, list):
            return
        for r, row in enumerate(data[: self.rows]):
            if isinstance(row, list):
                for c, cell in enumerate(row[: self.cols]):
                    if isinstance(cell, dict):
                        self.plots[r][c] = CropPlot.from_dict(cell)


class Player:
    def __init__(self, x: float, y: float, sprite_sets: dict[str, list[pygame.Surface]] | None = None):
        self.pos = pygame.Vector2(x, y)
        self.facing_dir = "front"
        self.speed = 240.0
        self.radius = 14
        self.stamina = 100.0
        self.max_stamina = 100.0
        self.collider = pygame.Rect(0, 0, 24, 16)
        self.sprite_sets = sprite_sets or {}
        self.idle_timer = self.idle_index = 0
        self.walk_timer = self.walk_index = 0
        self.is_moving = False
        self.action_name: str | None = None
        self.action_timer = 0.0
        self.action_frame_duration = 0.09
        self.sync_collider()

    @property
    def sort_y(self) -> float:
        return self.collider.bottom

    def sync_collider(self):
        self.collider.centerx = int(self.pos.x)
        self.collider.bottom = int(self.pos.y)

    def recover_stamina(self, dt: float, is_moving: bool):
        self.stamina = min(self.max_stamina, self.stamina + (1.5 if is_moving else 3.0) * dt)

    def spend_stamina(self, amount: float) -> bool:
        if self.stamina < amount:
            return False
        self.stamina -= amount
        return True

    def start_action(self, action_name: str, frame_duration: float = 0.09):
        if self.sprite_sets.get(action_name):
            self.action_name = action_name
            self.action_timer = 0.0
            self.action_frame_duration = frame_duration

    def update_animation(self, dt: float, is_moving: bool):
        if self.action_name:
            frames = self.sprite_sets.get(self.action_name) or []
            self.action_timer += dt
            if not frames or int(self.action_timer / self.action_frame_duration) >= len(frames):
                self.action_name = None
                self.action_timer = 0.0

        self.idle_timer += dt
        if self.idle_timer >= 0.24:
            self.idle_timer -= 0.24
            self.idle_index += 1

        if is_moving:
            if not self.is_moving:
                self.walk_timer = self.walk_index = 0
            else:
                self.walk_timer += dt
                if self.walk_timer >= 0.11:
                    self.walk_timer -= 0.11
                    self.walk_index += 1
        else:
            self.walk_timer = self.walk_index = 0
            self.facing_dir = "front"
        self.is_moving = is_moving

    def get_current_sprite(self) -> pygame.Surface | None:
        if self.action_name:
            frames = self.sprite_sets.get(self.action_name) or []
            if frames:
                return frames[min(len(frames) - 1, int(self.action_timer / self.action_frame_duration))]
        if not self.is_moving:
            idle = self.sprite_sets.get("idle") or []
            return idle[self.idle_index % len(idle)] if idle else None
        walk = self.sprite_sets.get(f"{self.facing_dir}_walk") or self.sprite_sets.get("idle") or []
        return walk[self.walk_index % len(walk)] if walk else None

    def move(self, dx: float, dy: float, dt: float, obstacles: list[pygame.Rect]):
        vec = pygame.Vector2(dx, dy)
        if vec.length_squared() > 0:
            vec = vec.normalize()
            new_dir = ("right" if vec.x > 0 else "left") if abs(vec.x) > abs(vec.y) else ("front" if vec.y > 0 else "back")
            if new_dir != self.facing_dir:
                self.facing_dir = new_dir
                self.walk_timer = self.walk_index = 0

        self.pos.x = max(self.radius, min(WORLD_WIDTH - self.radius, self.pos.x + vec.x * self.speed * dt))
        self.sync_collider()
        for r in obstacles:
            if self.collider.colliderect(r):
                if vec.x > 0:
                    self.collider.right = r.left
                elif vec.x < 0:
                    self.collider.left = r.right
                self.pos.x = self.collider.centerx

        self.pos.y = max(self.radius + 10, min(WORLD_HEIGHT - 6, self.pos.y + vec.y * self.speed * dt))
        self.sync_collider()
        for r in obstacles:
            if self.collider.colliderect(r):
                if vec.y > 0:
                    self.collider.bottom = r.top
                elif vec.y < 0:
                    self.collider.top = r.bottom
                self.pos.y = self.collider.bottom

    def draw(self, screen: pygame.Surface, cam_x: float, cam_y: float, show_debug: bool):
        dx, dy = int(self.pos.x - cam_x), int(self.pos.y - cam_y)
        pygame.draw.ellipse(screen, (15, 35, 20), pygame.Rect(dx - 16, dy - 6, 32, 12))
        sprite = self.get_current_sprite()
        if sprite:
            bob = -1 if (self.is_moving and self.walk_index % 2 == 1) else 0
            screen.blit(sprite, sprite.get_rect(midbottom=(dx, dy + 2 + bob)))
        else:
            body = pygame.Rect(0, 0, 26, 36)
            body.midbottom = (dx, dy)
            pygame.draw.rect(screen, (235, 195, 90), body, border_radius=6)
        if show_debug:
            pygame.draw.rect(screen, (255, 80, 80), self.collider.move(-int(cam_x), -int(cam_y)), width=2)


def remove_white_bg_clean(surf: pygame.Surface) -> pygame.Surface:
    rgba = surf.convert_alpha()
    w, h = rgba.get_size()
    if w <= 1 or h <= 1:
        return rgba
    rgba.lock()
    opaque = bytearray(w * h)
    for y in range(h):
        for x in range(w):
            r, g, b, a = rgba.get_at((x, y))
            min_c, sat = min(r, g, b), max(r, g, b) - min(r, g, b)
            if a < 20 or (min_c >= 205 and sat <= 35) or (min_c >= 180 and sat <= 16):
                rgba.set_at((x, y), (r, g, b, 0))
            else:
                opaque[y * w + x] = 1

    visited = bytearray(w * h)
    components = []
    for idx in range(w * h):
        if opaque[idx] and not visited[idx]:
            comp, stack = [], [idx]
            visited[idx] = 1
            while stack:
                cur = stack.pop()
                comp.append(cur)
                cx, cy = cur % w, cur // w
                for nx in range(max(0, cx - 1), min(w, cx + 2)):
                    for ny in range(max(0, cy - 1), min(h, cy + 2)):
                        nidx = ny * w + nx
                        if opaque[nidx] and not visited[nidx]:
                            visited[nidx] = 1
                            stack.append(nidx)
            components.append(comp)
    if components:
        keep = bytearray(w * h)
        for idx in max(components, key=len):
            keep[idx] = 1
        for idx in range(w * h):
            if opaque[idx] and not keep[idx]:
                x, y = idx % w, idx // w
                r, g, b, _ = rgba.get_at((x, y))
                rgba.set_at((x, y), (r, g, b, 0))
    rgba.unlock()
    return rgba


def _load_char_frame(path: Path | None) -> pygame.Surface | None:
    if not path or not path.exists():
        return None
    cleaned = remove_white_bg_clean(pygame.image.load(str(path)).convert_alpha())
    bb = cleaned.get_bounding_rect(min_alpha=40)
    if bb.width <= 0 or bb.height <= 0:
        bb = cleaned.get_bounding_rect(min_alpha=10)
    return cleaned.subsurface(bb).copy() if bb.width > 0 and bb.height > 0 else None


def normalize_sprite_sets(raw_sets: dict[str, list[pygame.Surface]], target_height: int) -> dict[str, list[pygame.Surface]]:
    if not raw_sets:
        return {}
    scaled_map, max_w = {}, 1
    for mode, frames in raw_sets.items():
        s_frames = []
        for f in frames:
            ratio = target_height / max(1, f.get_height())
            sf = pygame.transform.scale(f, (max(1, int(round(f.get_width() * ratio))), target_height))
            s_frames.append(sf)
            max_w = max(max_w, sf.get_width())
        if s_frames:
            scaled_map[mode] = s_frames
    out = {}
    for mode, s_frames in scaled_map.items():
        out[mode] = []
        for sf in s_frames:
            canvas = pygame.Surface((max_w + 8, target_height + 4), pygame.SRCALPHA)
            canvas.blit(sf, ((canvas.get_width() - sf.get_width()) // 2, canvas.get_height() - sf.get_height()))
            out[mode].append(canvas)
    return out


def remove_white_bg_surface(surf: pygame.Surface, threshold: int = 242) -> pygame.Surface:
    rgba = surf.convert_alpha()
    w, h = rgba.get_size()
    rgba.lock()
    for y in range(h):
        for x in range(w):
            r, g, b, a = rgba.get_at((x, y))
            if a and r >= threshold and g >= threshold and b >= threshold:
                rgba.set_at((x, y), (r, g, b, 0))
    rgba.unlock()
    return rgba


def load_tool_icons(folder: Path) -> dict[str, pygame.Surface]:
    tool_dir = folder / "工具"
    candidates = {
        "hoe": [tool_dir / "鋤頭.png", tool_dir / "hoe.png"],
        "sickle": [tool_dir / "鐮刀.png", tool_dir / "sickle.png"],
        "watering_can": [tool_dir / "灑水壺.png", tool_dir / "watering_can.png"],
    }
    icons: dict[str, pygame.Surface] = {}
    for item_id, paths in candidates.items():
        for path in paths:
            if path.exists():
                raw = pygame.image.load(str(path)).convert_alpha()
                icons[item_id] = remove_white_bg_surface(raw, WHITE_THRESHOLD)
                break
    return icons


def load_house_sprite(rect: pygame.Rect, folder: Path = ASSET_DIR) -> pygame.Surface:
    candidates = [folder / "初始小屋" / "小屋.png", HOUSE_SPRITE_PATH]
    house_path = next((p for p in candidates if p.exists()), None)
    if house_path is None:
        raise FileNotFoundError(f"找不到小屋原圖：{candidates[0]}")
    raw = pygame.image.load(str(house_path)).convert_alpha()
    cleaned = remove_white_bg_surface(raw, WHITE_THRESHOLD)
    bb = cleaned.get_bounding_rect(min_alpha=15)
    cropped = cleaned.subsurface(bb).copy() if (bb.width > 0 and bb.height > 0) else cleaned
    target_w = rect.width
    scale = target_w / max(1, cropped.get_width())
    target_h = max(rect.height, int(round(cropped.get_height() * scale)))
    return pygame.transform.scale(cropped, (target_w, target_h))


def load_assets(folder: Path):
    exts = {".png", ".jpg", ".jpeg", ".webp"}
    house_dir = (folder / "初始小屋").resolve()
    house_file = (folder / "初始小屋" / "小屋.png").resolve()
    logo_dir = (folder / "LOGO").resolve()
    walk_dir = (folder / "走路").resolve()
    grass_dir = (folder / "草地").resolve()
    farm_dir = (folder / "耕地").resolve()

    files = [
        p for p in sorted(folder.rglob("*"))
        if p.is_file() and p.suffix.lower() in exts
        and p.name not in ({"map_output.png", "LOGO.jpg", "app_icon.ico"} | SHEET_NAMES)
        and CUT_SPRITES_DIR not in p.parents
        and p.resolve() != house_file
        and house_dir not in p.resolve().parents
        and logo_dir not in p.resolve().parents
    ]
    if not files:
        raise FileNotFoundError(f"找不到圖片素材：{folder}")

    by_stem = {p.stem: p for p in files}
    char_stems = {
        "back": by_stem.get("背面_2") or by_stem.get("背面"),
        "bw1": by_stem.get("前進01"), "bw2": by_stem.get("前進02"),
        "front": by_stem.get("正面"), "fw1": by_stem.get("走路01"), "fw2": by_stem.get("走路02"),
        "right": by_stem.get("右側"), "rw1": by_stem.get("右1"), "rw2": by_stem.get("右2"),
        "left": by_stem.get("左側"), "lw1": by_stem.get("左1"), "lw2": by_stem.get("左2"),
    }
    char_paths = {p.resolve() for p in char_stems.values() if p}
    frames = {k: _load_char_frame(p) for k, p in char_stems.items()}

    raw_sets: dict[str, list[pygame.Surface]] = {}
    for dir_key, s_key, w1, w2 in (
        ("front", "front", "fw1", "fw2"),
        ("back", "back", "bw1", "bw2"),
        ("right", "right", "rw1", "rw2"),
        ("left", "left", "lw1", "lw2"),
    ):
        seq = [frames[s_key], frames[w1], frames[s_key], frames[w2]]
        seq = [s for s in seq if s is not None]
        if seq:
            raw_sets[f"{dir_key}_walk"] = seq
    for k in ("front", "back", "right", "left"):
        if frames[k]:
            raw_sets["idle"] = [frames[k]]
            break
    sprite_sets = normalize_sprite_sets(raw_sets, UNIFORM_CHAR_HEIGHT)

    trees, rocks, grass, farm = [], [], [], []
    for p in files:
        rp = p.resolve()
        if rp in char_paths or walk_dir in rp.parents:
            continue
        rel_parts = p.relative_to(folder).parts
        if "工具" in rel_parts[:-1] or "LOGO" in rel_parts[:-1]:
            continue
        tag = " ".join(part.lower() for part in rel_parts)
        if "logo" in tag or "icon" in tag or "小屋" in tag or "house" in tag:
            continue
        if "樹" in tag or "tree" in tag:
            try:
                trees.append(remove_white_bg_surface(pygame.image.load(str(p)), WHITE_THRESHOLD))
            except Exception:
                continue
        elif "石頭" in tag or "rock" in tag or "stone" in tag:
            rocks.append(remove_white_bg_surface(pygame.image.load(str(p)), WHITE_THRESHOLD))
        elif farm_dir in rp.parents or "耕地" in tag or "farm" in tag or "tilled" in tag:
            farm.append(p)
        elif grass_dir in rp.parents or "草地" in tag or "grass" in tag:
            grass.append(p)

    preferred_grass = folder / "草地" / "草地.jpg"
    if preferred_grass.exists():
        grass_surf = pygame.image.load(str(preferred_grass)).convert()
    elif grass:
        grass_surf = pygame.image.load(str(grass[0])).convert()
    else:
        grass_surf = pygame.Surface((TILE_SIZE, TILE_SIZE))
        grass_surf.fill((92, 158, 76))

    farm_surf = pygame.image.load(str(farm[0])).convert_alpha() if farm else None
    tool_icons = load_tool_icons(folder)
    return grass_surf, farm_surf, trees, rocks, sprite_sets, tool_icons


def make_prop(kind: str, sprite: pygame.Surface, cx: float, by: float) -> WorldProp:
    sw, sh = sprite.get_size()
    x, y = cx - sw / 2, by - sh
    col_w = max(14, int(sw * (0.24 if kind == "tree" else 0.68)))
    col_h = max(10, int(sh * (0.14 if kind == "tree" else 0.34)))
    col = pygame.Rect(int(x + (sw - col_w) / 2), int(y + sh - col_h - max(2, int(sh * 0.04))), col_w, col_h)
    return WorldProp(kind=kind, image=sprite, x=x, y=y, collider=col)


def generate_props(tree_surfs: list[pygame.Surface], rock_surfs: list[pygame.Surface], safe_rect: pygame.Rect, house_sprite: pygame.Surface) -> list[WorldProp]:
    house_rect = get_house_world_rect()
    house_y = float(house_rect.bottom - house_sprite.get_height())
    props: list[WorldProp] = [
        WorldProp(
            kind="house",
            image=house_sprite,
            x=float(house_rect.x),
            y=house_y,
            collider=house_rect.copy(),
        )
    ]

    if tree_surfs:
        for bx in range(35, WORLD_WIDTH - 34, BORDER_SPACING):
            for by in (72, WORLD_HEIGHT - 16):
                src = random.choice(tree_surfs)
                sp = pygame.transform.scale(src, (max(1, int(src.get_width() * TREE_SCALE)), max(1, int(src.get_height() * TREE_SCALE))))
                props.append(make_prop("tree", sp, bx, by))
        for by in range(120, WORLD_HEIGHT - 55, BORDER_SPACING):
            for bx in (36, WORLD_WIDTH - 36):
                src = random.choice(tree_surfs)
                sp = pygame.transform.scale(src, (max(1, int(src.get_width() * TREE_SCALE)), max(1, int(src.get_height() * TREE_SCALE))))
                props.append(make_prop("tree", sp, bx, by))
    if NUM_ROCKS > 0 and rock_surfs:
        placed = [safe_rect, house_rect] + [p.collider for p in props]
        for _ in range(NUM_ROCKS):
            for _ in range(40):
                src = random.choice(rock_surfs)
                sp = pygame.transform.scale(src, (max(1, int(src.get_width() * ROCK_SCALE)), max(1, int(src.get_height() * ROCK_SCALE))))
                prop = make_prop("rock", sp, random.randint(140, WORLD_WIDTH - 140), random.randint(180, WORLD_HEIGHT - 120))
                if not any(prop.collider.colliderect(r.inflate(16, 16)) for r in placed):
                    placed.append(prop.collider)
                    props.append(prop)
                    break
    return props


def save_game_state(player: Player, farm_grid: FarmGrid, inventory: InventorySystem, day: int, minutes: int, trading_system: TradingSystem | None = None) -> Path:
    SAVES_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    target = SAVES_DIR / f"save_{stamp}.json"
    if target.exists():
        target = SAVES_DIR / f"save_{stamp}_{random.randint(10, 99)}.json"
    target.write_text(json.dumps({
        "saved_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "day": day, "minutes": minutes,
        "player": {"x": player.pos.x, "y": player.pos.y, "stamina": player.stamina},
        "farm_grid": farm_grid.to_dict(),
        "inventory": inventory.to_dict(),
        "trading": trading_system.to_dict() if trading_system is not None else {},
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    return target


def load_game_state(path: Path, player: Player, farm_grid: FarmGrid, inventory: InventorySystem, trading_system: TradingSystem | None = None) -> tuple[int, int] | None:
    if not path.exists():
        return None
    data = json.loads(path.read_text(encoding="utf-8"))
    p = data.get("player", {})
    player.pos = pygame.Vector2(float(p.get("x", WORLD_WIDTH / 2)), float(p.get("y", WORLD_HEIGHT / 2)))
    player.stamina = min(player.max_stamina, float(p.get("stamina", player.max_stamina)))
    player.sync_collider()
    if "farm_grid" in data:
        farm_grid.load_from_dict(data["farm_grid"])
    if "inventory" in data:
        inventory.load_from_dict(data["inventory"])
    if trading_system is not None and isinstance(data.get("trading"), dict):
        trading_system.load_from_dict(data["trading"])
    return int(data.get("day", 1)), int(data.get("minutes", 360))


def perform_world_mouse_action(gx: int, gy: int, button: int, player: Player, farm_grid: FarmGrid, inventory: InventorySystem, popups: list[FloatingPopup]):
    if not (0 <= gx < farm_grid.cols and 0 <= gy < farm_grid.rows):
        return
    target_center = pygame.Vector2(gx * TILE_SIZE + TILE_SIZE / 2, gy * TILE_SIZE + TILE_SIZE / 2)
    if player.pos.distance_to(target_center) > TILE_SIZE * 4:
        popups.append(FloatingPopup(tr("距離太遠（最多 4 格）"), player.pos.x, player.pos.y - 48, (255, 130, 110)))
        return
    wx, wy = gx * TILE_SIZE + TILE_SIZE / 2, gy * TILE_SIZE + TILE_SIZE / 2
    if farm_grid.is_border_tile(gx, gy) or is_house_tile(gx, gy):
        return

    plot = farm_grid.plots[gy][gx]
    active = inventory.active_item
    tool_id = active.item_id if active else "hand"

    if button == 1 and plot.weed_type and not plot.tilled and plot.crop_type is None:
        if tool_id != "sickle":
            popups.append(FloatingPopup(tr("需拿著鐮刀才能除草"), wx, wy - 12, (255, 175, 95)))
            return
        plot.weed_type = None
        player.start_action("hoe", 0.08)
        drop_level = int(getattr(inventory, "farming_level", 1))
        drop_chance = 0.85 if drop_level <= 1 else 0.35
        if SEED_DROP_POOL and random.random() < drop_chance:
            eligible_seeds = [
                seed for seed in SEED_DROP_POOL
                if len(seed) >= 5 and seed[3] in SEED_UNLOCK_LEVELS
                and SEED_UNLOCK_LEVELS[seed[3]] <= int(getattr(inventory, "farming_level", 1))
            ]
            if eligible_seeds:
                seed_id, seed_name, seed_col, crop_key, _ = random.choice(eligible_seeds)
                cnt = random.randint(1, 2)
                if inventory.add_item(ItemStack(seed_id, seed_name, cnt, seed_col, "seed", "種", {"crop": crop_key})):
                    msg = tr(f"除草 +{cnt} {seed_name}")
                else:
                    msg = tr("背包已滿")
                popups.append(FloatingPopup(msg, wx, wy - 12, (165, 240, 125)))
        return

    if button == 1 and plot.is_mature and plot.crop_type:
        crop_key = plot.crop_type
        name = get_crop_cn_name(crop_key) or crop_key.replace("_crop", "")
        if inventory.add_item(ItemStack(f"item_{crop_key}", name, 2, (240, 200, 60), "crop", name[:2])):
            exp_per_crop = CROP_HARVEST_EXP.get(str(crop_key).lower(), 5)
            gained_exp = exp_per_crop * 2
            level_ups = inventory.add_farming_exp(gained_exp)
            popups.append(FloatingPopup(tr(f"收穫經驗 +{gained_exp} EXP"), wx, wy - 34, (145, 225, 255)))
            for new_level in level_ups:
                popups.append(FloatingPopup(tr(f"耕作等級提升！Lv.{new_level}"), wx, wy - 58, (255, 225, 95), life=2.0))
            if is_regrow_crop(crop_key) and "regrow" in farm_grid.plant_sprites.get("stages", {}).get(crop_key, {}):
                plot.growth = 0.0
                plot.growth_elapsed_seconds = 0.0
                plot.regrow_elapsed_game_minutes = 0.0
                plot.watered = False
                plot.regrowing = True
            else:
                plot.clear_crop()
                plot.watered = False
            popups.append(FloatingPopup(tr(f"收成 +2 {name}"), wx, wy - 12, (255, 225, 95)))

            if random.random() < 0.60:
                matched = next(
                    (seed for seed in SEED_DROP_POOL if len(seed) >= 5 and seed[3] == crop_key),
                    None,
                )
                if matched:
                    seed_id, seed_name, seed_col, _, _ = matched
                else:
                    seed_id = f"seed_{crop_key}"
                    seed_name = f"{name}種子"
                    seed_col = (215, 195, 75)
                seed_stack = ItemStack(seed_id, seed_name, 1, seed_col, "seed", "種", {"crop": crop_key})
                if inventory.add_item(_clone_one(seed_stack, 1)):
                    popups.append(FloatingPopup(tr(f"回收 +1 {seed_name}"), wx, wy - 80, (165, 240, 125)))
        else:
            popups.append(FloatingPopup(tr("背包已滿"), wx, wy - 12, (255, 150, 95)))
        return

    if tool_id == "hoe":
        if button == 1 and not plot.tilled and player.spend_stamina(3.0):
            plot.tilled = True
            player.start_action("hoe", 0.08)
        elif button == 3:
            plot.restore_to_grass()
    elif active and active.category == "seed":
        if button == 1 and plot.tilled and plot.crop_type is None and inventory.consume_active_one():
            plot.crop_type, plot.growth, plot.regrowing = active.extra.get("crop", "wheat"), 0.0, False
            plot.growth_elapsed_seconds = 0.0
            plot.regrow_elapsed_game_minutes = 0.0
            popups.append(FloatingPopup(tr(f"播種 {active.name}"), wx, wy - 10, (165, 240, 120)))
        elif button == 3 and plot.crop_type:
            plot.clear_crop()
            popups.append(FloatingPopup(tr("清除作物"), wx, wy - 10, (235, 185, 115)))
    elif tool_id == "watering_can":
        if button == 1:
            if not plot.tilled:
                popups.append(FloatingPopup(tr("需先翻土才能用灑水壺澆水"), wx, wy - 10, (255, 165, 95)))
            elif not plot.watered and player.spend_stamina(2.0):
                plot.watered = True
                player.start_action("water", 0.22)
                popups.append(FloatingPopup(tr("灑水壺澆水 (-2體)"), wx, wy - 10, (115, 205, 255)))
        elif button == 3:
            plot.watered = False
            popups.append(FloatingPopup(tr("取消澆水"), wx, wy - 10, (185, 215, 235)))


def draw_crop_growth_tooltip(screen: pygame.Surface, plot: CropPlot, mouse_pos: tuple[int, int], small_font: pygame.font.Font, quick_growth: bool):
    if not plot.crop_type:
        return
    percent = max(0.0, min(100.0, plot.growth))
    if percent >= 100.0:
        time_text = "已成熟，可收成"
    elif not plot.watered:
        time_text = "等待澆水（生長暫停）"
    else:
        multiplier = QUICK_GROWTH_MULTIPLIER if quick_growth else 1.0
        if plot.regrowing and is_regrow_crop(plot.crop_type):
            remaining_game_minutes = max(0.0, REGROW_GAME_MINUTES - plot.regrow_elapsed_game_minutes)
            remaining_seconds = remaining_game_minutes / max(0.001, GAME_MINUTES_PER_REAL_SEC * multiplier)
        else:
            total_seconds = CROP_GROWTH_SECONDS.get(str(plot.crop_type).lower(), 360)
            remaining_seconds = max(0.0, total_seconds - plot.growth_elapsed_seconds) / multiplier
        mins, secs = divmod(int(math.ceil(remaining_seconds)), 60)
        time_text = f"剩餘時間：{mins:02d}:{secs:02d}"

    name = get_crop_cn_name(plot.crop_type) or plot.crop_type
    lines = [f"{name}", f"生長進度：{percent:.1f}%", time_text]
    rendered = [small_font.render(line, True, (255, 255, 255)) for line in lines]
    width = max(item.get_width() for item in rendered) + 20
    height = sum(item.get_height() for item in rendered) + 18
    x, y = mouse_pos[0] + 16, mouse_pos[1] + 16
    x = min(x, SCREEN_WIDTH - width - 6)
    y = min(y, SCREEN_HEIGHT - height - 6)
    panel = pygame.Surface((width, height), pygame.SRCALPHA)
    panel.fill((0, 0, 0, 128))
    pygame.draw.rect(panel, (180, 180, 180, 150), panel.get_rect(), width=1, border_radius=5)
    screen.blit(panel, (x, y))
    yy = y + 7
    for item in rendered:
        screen.blit(item, (x + 10, yy))
        yy += item.get_height()


def get_font(size: int) -> pygame.font.Font:
    if LANG_MODE == "zh_cn":
        font_candidates = (
            ASSET_DIR / "fonts" / "SourceHanSansSC-Regular.otf",
            ASSET_DIR / "fonts" / "NotoSansCJK-SC-Regular.otf",
            ASSET_DIR / "fonts" / "SourceHanSansTC-Regular.otf",
            ASSET_DIR / "fonts" / "NotoSansCJK-TC-Regular.otf",
        )
    else:
        font_candidates = (
            ASSET_DIR / "fonts" / "SourceHanSansTC-Regular.otf",
            ASSET_DIR / "fonts" / "NotoSansCJK-TC-Regular.otf",
            ASSET_DIR / "fonts" / "SourceHanSansSC-Regular.otf",
            ASSET_DIR / "fonts" / "NotoSansCJK-SC-Regular.otf",
        )
    for font_path in font_candidates:
        if font_path.exists():
            return pygame.font.Font(str(font_path), size)
    for name in ("microsoftjhenghei", "mingliu", "simhei", "arial"):
        f = pygame.font.SysFont(name, size)
        if f:
            return f
    return pygame.font.Font(None, size)


def run_game():
    global LANG_MODE
    if SEED is not None:
        random.seed(SEED)
    pygame.init()
    saved_settings = load_game_settings()
    LANG_MODE = saved_settings.get("language", "zh_tw")
    screen = pygame.display.set_mode((SCREEN_WIDTH, SCREEN_HEIGHT))
    pygame.display.set_caption(tr("農場物語"))
    pygame.event.pump()
    clock = pygame.time.Clock()
    font, small_font = get_font(18), get_font(14)

    plant_sprites = load_crop_zip_sprites(TILE_SIZE)
    grass_surf, farm_surf, tree_surfs, rock_surfs, sprite_sets, tool_icons = load_assets(ASSET_DIR)
    house_rect = get_house_world_rect()
    house_sprite = load_house_sprite(house_rect, ASSET_DIR)

    farm_grid = FarmGrid(GRID_COLS, GRID_ROWS, TILE_SIZE, grass_surf, farm_surf, plant_sprites=plant_sprites)
    farm_grid.spawn_random_weeds(INITIAL_WEED_COUNT)

    item_icons = dict(plant_sprites.get("icons") or {})
    item_icons.update(tool_icons)
    inventory = InventorySystem(item_icons=item_icons)
    currency_icons = {}
    for currency_key, filename in (("gold", "金幣.png"), ("silver", "銀幣.png"), ("copper", "銅幣.png")):
        currency_path = ASSET_DIR / "貨幣" / filename
        try:
            icon = pygame.image.load(str(currency_path)).convert_alpha()
            currency_icons[currency_key] = pygame.transform.smoothscale(icon, (20, 20))
        except (pygame.error, OSError):
            print(f"[警告] 無法載入貨幣素材：{currency_path}")
    trading_system = TradingSystem(TILE_SIZE, WORLD_WIDTH, WORLD_HEIGHT)
    trading_system.item_factory = lambda item_id, name, count, color, category, short_label, extra: ItemStack(
        item_id, name, count, color, category, short_label, extra
    )
    trading_system.sync_unlocked(inventory, farm_grid)
    pause_menu = PauseMenu()
    bgm_manager = BGMManager(BGM_DIR, volume=pause_menu.bgm_volume)
    bgm_manager.start()
    lighting = LightingSystem(SCREEN_WIDTH, SCREEN_HEIGHT)
    brightness_overlay = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT), pygame.SRCALPHA)
    save_entries = list_save_entries()

    spawn_x = float(house_rect.centerx)
    spawn_y = float(min(WORLD_HEIGHT - 80, house_rect.bottom + 28))
    player = Player(spawn_x, spawn_y, sprite_sets=sprite_sets)
    safe_rect = pygame.Rect(int(player.pos.x) - 80, int(player.pos.y) - 80, 160, 160)
    props = generate_props(tree_surfs, rock_surfs, safe_rect, house_sprite)
    obstacles = [p.collider for p in props]
    popups: list[FloatingPopup] = []

    day, minutes = 1, 360
    time_accum = 0.0
    show_grid = False
    show_debug = False
    number_keys = [pygame.K_1, pygame.K_2, pygame.K_3, pygame.K_4, pygame.K_5, pygame.K_6, pygame.K_7, pygame.K_8, pygame.K_9]

    running = True
    held_movement_keys: set[int] = set()
    hotbar_name_timer = 0.0
    hotbar_name_text = ""
    movement_key_codes = {pygame.K_w, pygame.K_a, pygame.K_s, pygame.K_d,
                          pygame.K_UP, pygame.K_DOWN, pygame.K_LEFT, pygame.K_RIGHT}
    while running:
        dt = clock.tick(FPS) / 1000.0
        cam_x = max(0.0, min(WORLD_WIDTH - SCREEN_WIDTH, player.pos.x - SCREEN_WIDTH / 2))
        cam_y = max(0.0, min(WORLD_HEIGHT - SCREEN_HEIGHT, player.pos.y - SCREEN_HEIGHT / 2))

        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False
            elif event.type == BGM_END_EVENT:
                bgm_manager.handle_end_event()
            elif event.type == pygame.KEYDOWN and event.key == pygame.K_F2:
                LANG_MODE = "zh_cn" if LANG_MODE == "zh_tw" else "zh_tw"
                font, small_font = get_font(18), get_font(14)
                save_game_settings(pause_menu.brightness, pause_menu.quick_growth, LANG_MODE, pause_menu.bgm_volume)
                pygame.display.set_caption(tr("農場物語"))
            elif trading_system.open:
                if event.type == pygame.KEYUP:
                    held_movement_keys.discard(event.key)
                was_open = trading_system.open
                trading_system.handle_event(event, inventory, day, inventory.farming_level)
                if was_open and not trading_system.open:
                    held_movement_keys.clear()
            elif event.type == pygame.MOUSEWHEEL:
                if pause_menu.is_open:
                    pause_menu.handle_scroll(event.y, len(save_entries))
                else:
                    inventory.selected_hotbar = (inventory.selected_hotbar - event.y) % inventory.HOTBAR_SLOTS
                    selected_item = inventory.hotbar[inventory.selected_hotbar]
                    hotbar_name_text = selected_item.name if selected_item else ""
                    hotbar_name_timer = 1.5 if hotbar_name_text else 0.0
            elif event.type == pygame.MOUSEMOTION:
                drag_kind = pause_menu.handle_motion(event.pos)
                if drag_kind == "bgm_changed":
                    bgm_manager.set_volume(pause_menu.bgm_volume)
                    save_game_settings(pause_menu.brightness, pause_menu.quick_growth, LANG_MODE, pause_menu.bgm_volume)
                elif drag_kind == "brightness_changed":
                    save_game_settings(pause_menu.brightness, pause_menu.quick_growth, LANG_MODE, pause_menu.bgm_volume)
            elif event.type == pygame.MOUSEBUTTONUP:
                pause_menu.handle_mouseup(event.button)
                if event.button == 1:
                    save_game_settings(pause_menu.brightness, pause_menu.quick_growth, LANG_MODE, pause_menu.bgm_volume)
            elif event.type == pygame.WINDOWFOCUSLOST:
                held_movement_keys.clear()
            elif event.type == pygame.KEYUP:
                held_movement_keys.discard(event.key)
            elif event.type == pygame.KEYDOWN:
                if event.key in movement_key_codes:
                    held_movement_keys.add(event.key)
                if event.key == pygame.K_ESCAPE:
                    if pause_menu.is_open:
                        pause_menu.close()
                    elif inventory.is_open:
                        inventory.toggle()
                    else:
                        save_entries = list_save_entries()
                        pause_menu.open()
                elif pause_menu.is_open:
                    continue
                elif event.key == pygame.K_b:
                    inventory.toggle()
                elif event.key == pygame.K_r:
                    if event.mod & pygame.KMOD_SHIFT and not inventory.is_open:
                        player = Player(spawn_x, spawn_y, sprite_sets=sprite_sets)
                        inventory.reset_default_items()
                        farm_grid.reset()
                        farm_grid.spawn_random_weeds(INITIAL_WEED_COUNT)
                        popups.clear()
                        day, minutes = 1, 360
                        time_accum = 0.0
                    else:
                        inventory.sort_by_name()
                elif event.key in number_keys:
                    inventory.selected_hotbar = number_keys.index(event.key)
                elif not inventory.is_open:
                    if event.key == pygame.K_f and trading_system.interact(player.pos):
                        trading_system.sync_unlocked(inventory, farm_grid)
                        trading_system.open = True
                        held_movement_keys.clear()
                    elif event.key == pygame.K_F1:
                        show_debug = not show_debug
                    elif event.key == pygame.K_t:
                        minutes += 240
                        farm_grid.advance_day_crops()
                        player.stamina = min(player.max_stamina, player.stamina + 35.0)
                        while minutes >= 1440:
                            minutes -= 1440
                            day += 1
            elif event.type == pygame.MOUSEBUTTONDOWN:
                if pause_menu.is_open:
                    payload = pause_menu.handle_click(event.pos, event.button)
                    if payload:
                        action, arg = payload
                        if action == "tab":
                            pause_menu.tab = str(arg)
                            pause_menu.status_message = ""
                            if pause_menu.tab == "saves":
                                save_entries = list_save_entries()
                        elif action == "toggle_grid":
                            show_grid = not show_grid
                            pause_menu.status_message = tr("網格顯示：開啟") if show_grid else tr("網格顯示：關閉")
                        elif action == "brightness_changed":
                            save_game_settings(pause_menu.brightness, pause_menu.quick_growth, LANG_MODE, pause_menu.bgm_volume)
                            pause_menu.status_message = tr("遊戲亮度") + f"：{int(round(pause_menu.brightness * 100))}%"
                        elif action == "bgm_changed":
                            bgm_manager.set_volume(pause_menu.bgm_volume)
                            save_game_settings(pause_menu.brightness, pause_menu.quick_growth, LANG_MODE, pause_menu.bgm_volume)
                            pause_menu.status_message = tr("BGM 音量") + f"：{int(round(pause_menu.bgm_volume * 100))}%"
                        elif action == "toggle_quick_growth":
                            pause_menu.quick_growth = not pause_menu.quick_growth
                            save_game_settings(pause_menu.brightness, pause_menu.quick_growth, LANG_MODE, pause_menu.bgm_volume)
                            pause_menu.status_message = tr("測試用快速生長：開啟") if pause_menu.quick_growth else tr("測試用快速生長：關閉")
                        elif action == "resume":
                            pause_menu.close()
                        elif action == "save_new":
                            saved_path = save_game_state(player, farm_grid, inventory, day, minutes, trading_system)
                            save_entries = list_save_entries()
                            pause_menu.status_message = tr(f"已存檔：{saved_path.stem}")
                        elif action == "load_path" and isinstance(arg, Path):
                            loaded = load_game_state(arg, player, farm_grid, inventory, trading_system)
                            if loaded:
                                day, minutes = loaded
                                time_accum = 0.0
                                pause_menu.status_message = tr(f"已載入：{arg.stem}")
                            else:
                                pause_menu.status_message = tr("載入失敗")
                        elif action == "delete_path" and isinstance(arg, Path):
                            try:
                                arg.unlink(missing_ok=True)
                                save_entries = list_save_entries()
                                pause_menu.status_message = tr(f"已刪除：{arg.stem}")
                            except Exception:
                                pause_menu.status_message = tr("刪除失敗")
                        elif action == "quit":
                            running = False
                elif inventory.is_open:
                    inventory.handle_click(event.pos, event.button, getattr(event, "mod", 0))
                elif event.button in (1, 3):
                    cell = farm_grid.world_to_grid_or_none(event.pos[0] + cam_x, event.pos[1] + cam_y)
                    if cell:
                        perform_world_mouse_action(cell[0], cell[1], event.button, player, farm_grid, inventory, popups)

        if hotbar_name_timer > 0:
            hotbar_name_timer = max(0.0, hotbar_name_timer - dt)
        if not inventory.is_open and not pause_menu.is_open and not trading_system.open:
            pygame.event.pump()
            keys = pygame.key.get_pressed()
            pressed = lambda key: bool(keys[key]) or key in held_movement_keys
            dx = int(pressed(pygame.K_d) or pressed(pygame.K_RIGHT)) - int(pressed(pygame.K_a) or pressed(pygame.K_LEFT))
            dy = int(pressed(pygame.K_s) or pressed(pygame.K_DOWN)) - int(pressed(pygame.K_w) or pressed(pygame.K_UP))
            moving = bool(dx or dy)
            player.move(dx, dy, dt, obstacles)
            player.update_animation(dt, moving)
            player.recover_stamina(dt, moving)

            time_accum += dt * GAME_MINUTES_PER_REAL_SEC
            if time_accum >= 1.0:
                add_min = int(time_accum)
                time_accum -= add_min
                minutes += add_min
            if minutes >= 1440:
                minutes -= 1440
                day += 1
                farm_grid.advance_day_crops()
                trading_system.sync_unlocked(inventory, farm_grid)
                trading_system.advance_day(day, inventory.farming_level, trading_system.unlocked_crops)
            farm_grid.update_growth(dt, GAME_MINUTES_PER_REAL_SEC, pause_menu.quick_growth)
            for p in popups:
                p.update(dt)
            popups = [p for p in popups if p.life > 0]
        else:
            player.update_animation(dt, False)

        cam_x = max(0.0, min(WORLD_WIDTH - SCREEN_WIDTH, player.pos.x - SCREEN_WIDTH / 2))
        cam_y = max(0.0, min(WORLD_HEIGHT - SCREEN_HEIGHT, player.pos.y - SCREEN_HEIGHT / 2))
        mx, my = pygame.mouse.get_pos()
        hover_cell = None if (inventory.is_open or pause_menu.is_open or trading_system.open) else farm_grid.world_to_grid_or_none(mx + cam_x, my + cam_y)

        farm_grid.draw(screen, cam_x, cam_y, show_grid, hover_cell, show_debug)
        renderables = [(p.sort_y, "prop", p) for p in props] + [(player.sort_y, "player", player)]
        for _, kind, obj in sorted(renderables, key=lambda x: x[0]):
            if kind == "prop":
                prop: WorldProp = obj
                dx, dy = int(prop.x - cam_x), int(prop.y - cam_y)
                if -prop.image.get_width() <= dx <= SCREEN_WIDTH and -prop.image.get_height() <= dy <= SCREEN_HEIGHT:
                    screen.blit(prop.image, (dx, dy))
                    if show_debug:
                        pygame.draw.rect(screen, (80, 220, 255), prop.collider.move(-int(cam_x), -int(cam_y)), width=2)
            else:
                obj.draw(screen, cam_x, cam_y, show_debug)

        trader_near = trading_system.interact(player.pos)
        trading_system.draw_npc(screen, cam_x, cam_y, font, near=trader_near and not pause_menu.is_open and not inventory.is_open, tick=pygame.time.get_ticks())
        lighting.render(screen, minutes, cam_x, cam_y, player.pos, house_rect)

        if hover_cell and not inventory.is_open and not pause_menu.is_open:
            hx, hy = hover_cell
            if 0 <= hx < farm_grid.cols and 0 <= hy < farm_grid.rows:
                hovered_plot = farm_grid.plots[hy][hx]
                if hovered_plot.tilled and hovered_plot.crop_type:
                    tile_center = pygame.Vector2(hx * TILE_SIZE + TILE_SIZE / 2, hy * TILE_SIZE + TILE_SIZE / 2)
                    if player.pos.distance_to(tile_center) <= TILE_SIZE * 4:
                        draw_crop_growth_tooltip(screen, hovered_plot, (mx, my), small_font, pause_menu.quick_growth)

        for pop in popups:
            ts = small_font.render(pop.text, True, pop.color)
            sx, sy = int(pop.x - cam_x - ts.get_width() / 2), int(pop.y - cam_y - ts.get_height() / 2)
            bg = pygame.Surface((ts.get_width() + 8, ts.get_height() + 4), pygame.SRCALPHA)
            bg.fill((15, 15, 15, int(max(0, min(255, 180 * pop.life)))))
            screen.blit(bg, (sx - 4, sy - 2))
            screen.blit(ts, (sx, sy))

        if pause_menu.brightness < 1.0:
            dark_alpha = int(round((1.0 - pause_menu.brightness) / (1.0 - pause_menu.MIN_BRIGHTNESS) * 165))
            brightness_overlay.fill((0, 0, 0, max(0, min(165, dark_alpha))))
            screen.blit(brightness_overlay, (0, 0))
        elif pause_menu.brightness > 1.0:
            lift_ratio = (pause_menu.brightness - 1.0) / (pause_menu.MAX_BRIGHTNESS - 1.0)
            lift = int(round(max(0.0, min(1.0, lift_ratio)) * 32))
            if lift > 0:
                brightness_overlay.fill((lift, int(lift * 0.96), int(lift * 0.85), 0))
                screen.blit(brightness_overlay, (0, 0), special_flags=pygame.BLEND_RGB_ADD)

        hour_now = (minutes // 60) % 24
        hud_w, hud_h = 230, 74
        hud_x, hud_y = (SCREEN_WIDTH - hud_w) // 2, 14
        hud_bg = pygame.Surface((hud_w, hud_h), pygame.SRCALPHA)
        hud_bg.fill((15, 15, 15, 165))
        screen.blit(hud_bg, (hud_x, hud_y))
        pygame.draw.rect(screen, (95, 95, 95), (hud_x, hud_y, hud_w, hud_h), width=1, border_radius=4)
        phase_lbl = tr("夜") if (hour_now >= 18 or hour_now < 6) else tr("晝")
        day_surf = font.render(
            tr(f"第 {day} 天") + f" [{phase_lbl}] {(minutes // 60) % 24:02d}:{minutes % 60:02d}",
            True,
            (255, 240, 175),
        )
        screen.blit(day_surf, day_surf.get_rect(centerx=hud_x + hud_w // 2, y=hud_y + 8))
        bar = pygame.Rect(hud_x + 12, hud_y + 40, hud_w - 24, 18)
        pygame.draw.rect(screen, (45, 45, 45), bar, border_radius=3)
        pygame.draw.rect(screen, (95, 210, 115), (bar.x, bar.y, int(bar.width * max(0.0, min(1.0, player.stamina / player.max_stamina))), bar.height), border_radius=3)
        stam_lbl = small_font.render(tr("體力") + f" {int(player.stamina)}/{int(player.max_stamina)}", True, (255, 255, 255))
        screen.blit(stam_lbl, stam_lbl.get_rect(center=bar.center))

        inventory.draw_hotbar(screen, font, small_font)
        if hotbar_name_timer > 0 and hotbar_name_text:
            alpha = min(255, int(255 * min(1.0, hotbar_name_timer / 0.35)))
            name_font = get_font(max(13, small_font.get_height() - 1))
            name_font.set_bold(True)
            label_str = tr(hotbar_name_text)
            name_surf = name_font.render(label_str, True, (255, 255, 255))
            outline_surf = name_font.render(label_str, True, (15, 15, 15))
            tip_x = (SCREEN_WIDTH - name_surf.get_width()) // 2
            tip_y = SCREEN_HEIGHT - 132
            outline_surf.set_alpha(alpha)
            name_surf.set_alpha(alpha)
            for ox, oy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                screen.blit(outline_surf, (tip_x + ox, tip_y + oy))
            screen.blit(name_surf, (tip_x, tip_y))
        inventory.draw_inventory_modal(screen, player.pos, player.stamina, player.max_stamina, day, font, small_font, currency_icons)
        pause_menu.draw(screen, day, minutes, show_grid, save_entries, font, small_font)
        trading_system.draw(screen, inventory, font, small_font, currency_icons, inventory.farming_level)

        pygame.display.flip()

    pygame.quit()


if __name__ == "__main__":
    run_game()
