from collections import deque
from pathlib import Path
import random
import re
import pygame

# ===== 場景與網格設定 =====
ASSET_DIR = Path(__file__).resolve().parent
CROP_PACK_DIRS = [ASSET_DIR / "農作物", ASSET_DIR / "crops"]
SAVE_PATH = ASSET_DIR / "save_data.json"
CUT_SPRITES_DIR = ASSET_DIR / "cut_sprites"

FLOWER_SHEET_NAME = "花.jpeg"
CROP_SHEET_NAME = "農作物.jpeg"
WEED_TRANSPARENT_NAME = "雜草_透明.png"
WEED_SHEET_NAMES = ("雜草_透明.png", "雜草_2.png", "雜草.png")

SCREEN_WIDTH = 1280
SCREEN_HEIGHT = 720

TILE_SIZE = 64
GRID_COLS = 32  # 32 * 64 = 2048 寬
GRID_ROWS = 25  # 25 * 64 = 1600 高
WORLD_WIDTH = GRID_COLS * TILE_SIZE
WORLD_HEIGHT = GRID_ROWS * TILE_SIZE

# 外圍不可耕種/不可互動邊界格數
BORDER_MARGIN_TILES = 1

FPS = 60
SEED = 42

GRASS_ROTATE_MODE = "checker"
TREE_SCALE = 0.225
BORDER_SPACING = 65
NUM_ROCKS = 0
ROCK_SCALE = 0.45

# 雜草生成與種子/農作物掉落設定
INITIAL_WEED_COUNT = 32
DAILY_WEED_SPAWN_COUNT = 8
WEED_TYPES = ["weed_tuft"]

WEED_SPAWN_COUNT = 28
WEED_MIN_SPACING = 3
WEED_CROP_DROP_CHANCE = 0.75

# ===== 作物分類設定（僅針對壓縮檔內實際存在的品項） =====
DIRECT_CROPS: set[str] = {
    "beetroot",     # 甜菜根
    "broccoli",     # 花椰菜
    "carrot",       # 胡蘿蔔
    "cauliflower",  # 白花椰菜
    "celery",       # 芹菜
    "eggplant",     # 茄子
    "leek",         # 韭蔥
    "lettuce",      # 生菜
    "onion",        # 洋蔥
    "potato",       # 馬鈴薯
    "pumpkin",      # 南瓜
    "radish",       # 蘿蔔
}

REGROW_CROPS: set[str] = {
    "bamboo",       # 竹子
    "berry",        # 莓果
    "grape",        # 葡萄
}

CUSTOM_ANALYSIS_CROPS: set[str] = {
    "corn",         # 玉米
    "pepper",       # 辣椒
    "tomato",       # 番茄
    "wheat",        # 小麥
}

DECOR_ONLY_PLANTS: set[str] = {
    "tallgrass",    # 高草（只用於環境裝飾）
}

# 僅保留同作物別名，不新增花卉或不存在的作物
CROP_KEY_ALIASES: dict[str, str] = {
    "chili": "pepper",
}

# 種子掉落池改由壓縮檔實際載入結果動態建立（保留預設空清單作型別相容）
SEED_DROP_POOL: list[tuple[str, str, tuple[int, int, int], str, bool]] = []

CROP_CN_NAMES: dict[str, str] = {
    "bamboo": "竹筍",
    "beetroot": "甜菜根",
    "berry": "莓果",
    "broccoli": "花椰菜",
    "carrot": "胡蘿蔔",
    "cauliflower": "白花椰菜",
    "celery": "芹菜",
    "corn": "玉米",
    "eggplant": "茄子",
    "grape": "葡萄",
    "leek": "韭蔥",
    "lettuce": "萵苣",
    "onion": "洋蔥",
    "pepper": "辣椒",
    "potato": "馬鈴薯",
    "pumpkin": "南瓜",
    "radish": "蘿蔔",
    "tomato": "番茄",
    "wheat": "小麥",
}

# 所有方向與動作模式的統一角色目標身高（像素）
UNIFORM_CHAR_HEIGHT = 76
WHITE_THRESHOLD = 242

# 統一輸出精靈圖尺寸
UNIFORM_TILE_SPRITE_SIZE = TILE_SIZE - 12
UNIFORM_ICON_SIZE = 34


def normalize_crop_key(crop_key: str | None) -> str:
    if not crop_key:
        return ""
    k = crop_key.strip().lower()
    if k.startswith("seed_"):
        k = k[5:]
    elif k.startswith("item_"):
        k = k[5:]
    return CROP_KEY_ALIASES.get(k, k)


def get_crop_cn_name(crop_key: str | None) -> str:
    if not crop_key:
        return "未知作物"
    norm = normalize_crop_key(crop_key)
    return CROP_CN_NAMES.get(crop_key) or CROP_CN_NAMES.get(norm) or norm.replace("_crop", "")


def is_regrow_crop(crop_key: str | None) -> bool:
    return normalize_crop_key(crop_key) in REGROW_CROPS


def remove_dark_sheet_bg(surf: pygame.Surface) -> pygame.Surface:
    """去除深棕／深灰表格背景與格線，保留植物/種子/物品像素"""
    rgba = surf.convert_alpha()
    w, h = rgba.get_size()
    if w <= 0 or h <= 0:
        return rgba

    rgba.lock()
    for y in range(h):
        for x in range(w):
            r, g, b, a = rgba.get_at((x, y))
            if a == 0:
                continue
            max_c = max(r, g, b)
            min_c = min(r, g, b)
            sat = max_c - min_c
            if max_c < 105 and sat < 35:
                rgba.set_at((x, y), (r, g, b, 0))
            elif max_c < 125 and sat < 20 and r >= g >= b:
                fade = int(a * max(0.0, min(1.0, (max_c - 95) / 30.0)))
                rgba.set_at((x, y), (r, g, b, fade))
    rgba.unlock()
    return rgba


def fit_and_center_sprite(
    surf: pygame.Surface,
    box_w: int,
    box_h: int | None = None,
    anchor_bottom: bool = False,
) -> pygame.Surface:
    """等比縮放並放入透明畫布；預設 anchor_bottom=False 以完全置中對齊耕地格子"""
    if box_h is None:
        box_h = box_w
    canvas = pygame.Surface((box_w, box_h), pygame.SRCALPHA)
    bb = surf.get_bounding_rect(min_alpha=15)
    if bb.width <= 0 or bb.height <= 0:
        return canvas

    cropped = surf.subsurface(bb)
    inner_w = max(1, box_w - 4)
    inner_h = max(1, box_h - 4)
    scale = min(inner_w / max(1, cropped.get_width()), inner_h / max(1, cropped.get_height()))
    new_w = max(1, int(round(cropped.get_width() * scale)))
    new_h = max(1, int(round(cropped.get_height() * scale)))
    scaled = pygame.transform.scale(cropped, (new_w, new_h))

    dest_x = (box_w - new_w) // 2
    dest_y = (box_h - new_h - 2) if anchor_bottom else (box_h - new_h) // 2
    canvas.blit(scaled, (dest_x, dest_y))
    return canvas


def _is_weed_bg_pixel(r: int, g: int, b: int, a: int, mode: str) -> bool:
    if a == 0:
        return True
    if g - r >= 12 and g - b >= 6:
        return False
    max_c = max(r, g, b)
    min_c = min(r, g, b)
    sat = max_c - min_c
    if mode == "checker":
        return sat <= 18 and max_c >= 145
    return sat <= 22 and max_c <= 145


def remove_weed_bg_floodfill(surf: pygame.Surface) -> pygame.Surface:
    """從四邊 flood-fill 清除棋盤格或深灰背景，保留雜草本體與黑描邊"""
    rgba = surf.convert_alpha()
    w, h = rgba.get_size()
    if w <= 0 or h <= 0:
        return rgba

    edge_vals: list[int] = []
    rgba.lock()
    for x in range(w):
        for y in (0, h - 1):
            r, g, b, a = rgba.get_at((x, y))
            if a > 0:
                edge_vals.append(max(r, g, b))
    for y in range(h):
        for x in (0, w - 1):
            r, g, b, a = rgba.get_at((x, y))
            if a > 0:
                edge_vals.append(max(r, g, b))

    avg_edge = (sum(edge_vals) / len(edge_vals)) if edge_vals else 0.0
    mode = "checker" if avg_edge >= 140.0 else "dark"

    out = rgba.copy()
    visited = [[False] * w for _ in range(h)]
    q: deque[tuple[int, int]] = deque()

    for x in range(w):
        for y in (0, h - 1):
            r, g, b, a = out.get_at((x, y))
            if _is_weed_bg_pixel(r, g, b, a, mode):
                visited[y][x] = True
                q.append((x, y))
                out.set_at((x, y), (0, 0, 0, 0))
    for y in range(h):
        for x in (0, w - 1):
            if visited[y][x]:
                continue
            r, g, b, a = out.get_at((x, y))
            if _is_weed_bg_pixel(r, g, b, a, mode):
                visited[y][x] = True
                q.append((x, y))
                out.set_at((x, y), (0, 0, 0, 0))

    while q:
        cx, cy = q.popleft()
        for nx, ny in ((cx + 1, cy), (cx - 1, cy), (cx, cy + 1), (cx, cy - 1)):
            if 0 <= nx < w and 0 <= ny < h and not visited[ny][nx]:
                r, g, b, a = out.get_at((nx, ny))
                if _is_weed_bg_pixel(r, g, b, a, mode):
                    visited[ny][nx] = True
                    q.append((nx, ny))
                    out.set_at((nx, ny), (0, 0, 0, 0))

    for y in range(h):
        for x in range(w):
            r, g, b, a = out.get_at((x, y))
            if a == 0 or visited[y][x]:
                continue
            if mode == "checker":
                if (g - r < 8) and (max(r, g, b) > 55):
                    out.set_at((x, y), (0, 0, 0, 0))
            else:
                if (g - r < 10) and (max(r, g, b) - min(r, g, b) <= 18) and (max(r, g, b) > 45):
                    out.set_at((x, y), (0, 0, 0, 0))
    out.unlock()

    bb = out.get_bounding_rect(min_alpha=20)
    return out.subsurface(bb).copy() if bb.width > 0 and bb.height > 0 else out


def _weed_source_candidates() -> list[Path]:
    """支援根目錄舊素材，以及專案內實際使用的 雜草/雜草.png。"""
    return [
        ASSET_DIR / WEED_TRANSPARENT_NAME,
        ASSET_DIR / "雜草_2.png",
        ASSET_DIR / "雜草.png",
        ASSET_DIR / "雜草" / "雜草.png",
    ]


def export_transparent_weed(src_name: str = "雜草_2.png", dst_name: str = WEED_TRANSPARENT_NAME) -> Path | None:
    """將雜草素材去背後輸出透明 PNG；支援專案內的 雜草/雜草.png。"""
    dst = ASSET_DIR / dst_name
    if dst.exists() and dst.is_file():
        return dst
    candidates = [ASSET_DIR / src_name] + [p for p in _weed_source_candidates() if p.name != WEED_TRANSPARENT_NAME]
    for src in candidates:
        if src.exists() and src.is_file():
            raw = pygame.image.load(str(src)).convert_alpha()
            cleaned = remove_weed_bg_floodfill(raw)
            pygame.image.save(cleaned, str(dst))
            return dst
    return None


def load_weed_sprites(tile_size: int) -> dict[str, pygame.Surface]:
    """載入去背後的雜草圖；若沒有預先去背圖，會讀取 雜草/雜草.png。"""
    paths = _weed_source_candidates()
    for path in paths:
        if not (path.exists() and path.is_file()):
            continue
        raw = pygame.image.load(str(path)).convert_alpha()
        cleaned = raw if path.name == WEED_TRANSPARENT_NAME else remove_weed_bg_floodfill(raw)
        clean = pygame.Surface(cleaned.get_size(), pygame.SRCALPHA)
        clean.blit(cleaned, (0, 0))
        bb = clean.get_bounding_rect(min_alpha=20)
        if bb.width <= 0 or bb.height <= 0:
            continue
        cropped = clean.subsurface(bb).copy()
        sprite = fit_and_center_sprite(cropped, tile_size - 8, tile_size - 12, anchor_bottom=True)
        # 遊戲目前生成的 weed_tuft 對應專案實際提供的雜草圖片。
        return {"weed_tuft": sprite}
    return {}


def generate_sparse_weed_positions(
    cols: int = GRID_COLS,
    rows: int = GRID_ROWS,
    count: int = WEED_SPAWN_COUNT,
    min_spacing: int = WEED_MIN_SPACING,
    margin: int = BORDER_MARGIN_TILES,
    blocked: set[tuple[int, int]] | None = None,
    seed: int = SEED,
) -> list[tuple[int, int, str]]:
    rng = random.Random(seed)
    blocked_set = set(blocked or ())
    candidates = [
        (x, y)
        for y in range(margin, rows - margin)
        for x in range(margin, cols - margin)
        if (x, y) not in blocked_set
    ]
    rng.shuffle(candidates)

    placed: list[tuple[int, int, str]] = []
    for x, y in candidates:
        if len(placed) >= count:
            break
        if all(max(abs(x - px), abs(y - py)) >= min_spacing for px, py, _ in placed):
            placed.append((x, y, "weed_tuft"))
    return placed


def clear_weed_at(
    weeds: list[tuple[int, int, str]],
    gx: int,
    gy: int,
    available_crop_keys: list[str] | None = None,
    rng: random.Random | None = None,
) -> tuple[bool, str | None]:
    for i, (wx, wy, _kind) in enumerate(weeds):
        if wx == gx and wy == gy:
            weeds.pop(i)
            r = rng or random.Random()
            if r.random() > WEED_CROP_DROP_CHANCE:
                return True, None
            keys = available_crop_keys or [entry[3] for entry in SEED_DROP_POOL]
            if not keys:
                keys = sorted(DIRECT_CROPS | REGROW_CROPS | CUSTOM_ANALYSIS_CROPS)
            return True, (f"item_{normalize_crop_key(r.choice(keys))}" if keys else None)
    return False, None


def draw_weeds_overlay(
    screen: pygame.Surface,
    weeds: list[tuple[int, int, str]],
    sprites: dict[str, dict[str, pygame.Surface]],
    cam_x: int = 0,
    cam_y: int = 0,
    tile_size: int = TILE_SIZE,
) -> None:
    """在既有綠草地上疊加去背雜草（依 y 軸排序，不重畫草地）"""
    weed_map = sprites.get("weeds", {})
    if not weed_map or not weeds:
        return
    fallback = weed_map.get("weed_tuft") or next(iter(weed_map.values()), None)
    if fallback is None:
        return

    for gx, gy, kind in sorted(weeds, key=lambda item: item[1]):
        surf = weed_map.get(kind, fallback)
        dx = gx * tile_size + (tile_size - surf.get_width()) // 2 - cam_x
        dy = (gy + 1) * tile_size - surf.get_height() - cam_y
        screen.blit(surf, (dx, dy))


def _slice_strip_frames(surf: pygame.Surface, stem: str) -> list[pygame.Surface]:
    """切分橫向精靈條（依檔名或 16px 單格寬自動算格數）"""
    sw, sh = surf.get_size()
    if sw <= 0 or sh <= 0:
        return []

    m = re.search(r"(\d+)x(\d+)(?:[_x](\d+)(?:frames)?)?", stem, re.IGNORECASE)
    if m:
        fw = int(m.group(1))
        fh = int(m.group(2))
        count = int(m.group(3)) if m.group(3) else (sw // fw if fw > 0 else 0)
        if fw > 0 and fh > 0 and count > 0:
            frames = [
                surf.subsurface((i * fw, 0, fw, fh)).copy()
                for i in range(count)
                if i * fw + fw <= sw and fh <= sh
            ]
            if frames:
                return frames

    if sw >= 16 and sw % 16 == 0:
        count = sw // 16
        fh = min(sh, 32) if sh >= 32 else sh
        if count >= 2:
            return [surf.subsurface((i * 16, 0, 16, fh)).copy() for i in range(count)]

    if sh > 0 and sw > sh and sw % sh == 0:
        count = sw // sh
        return [surf.subsurface((i * sh, 0, sh, sh)).copy() for i in range(count)]

    return [surf.copy()]


def _fit_stages_map(raw_map: dict[str, pygame.Surface], box_w: int, box_h: int) -> dict[str, pygame.Surface]:
    return {
        k: fit_and_center_sprite(v, box_w, box_h, anchor_bottom=False)
        for k, v in raw_map.items()
    }


def _build_direct_stages(norm_key: str, frames: list[pygame.Surface], box_w: int, box_h: int) -> dict[str, pygame.Surface]:
    """可直接使用類別：依原始生長圖逐格作為階段（茄子 harvest 往左退一格）"""
    n = len(frames)
    if n == 1:
        single = frames[0]
        return _fit_stages_map(
            {"s1": single, "s2": single, "s3": single, "s4": single, "harvest": single, "withered": single},
            box_w,
            box_h,
        )

    pool = frames[1:6] if n >= 7 else frames[1:]
    if not pool:
        pool = frames

    m = len(pool)
    indices = [
        0,
        min(m - 1, max(0, int(round((m - 1) * 0.25)))),
        min(m - 1, max(0, int(round((m - 1) * 0.50)))),
        min(m - 1, max(0, int(round((m - 1) * 0.75)))),
    ]
    harvest_frame = frames[-3] if (norm_key == "eggplant" and n >= 3) else pool[-1]
    withered_frame = frames[-1]

    raw_map = {
        "s1": pool[indices[0]],
        "s2": pool[indices[1]],
        "s3": pool[indices[2]],
        "s4": pool[indices[3]],
        "harvest": harvest_frame,
        "withered": withered_frame,
    }
    return _fit_stages_map(raw_map, box_w, box_h)


def _build_regrow_stages(frames: list[pygame.Surface], box_w: int, box_h: int) -> dict[str, pygame.Surface]:
    """需要額外設定類別（竹子/莓果/葡萄）：生長圖可直接用，但獨立建立 regrow 留杆階段"""
    stages = _build_direct_stages("", frames, box_w, box_h)
    n = len(frames)
    if n >= 7:
        regrow_frame = frames[4]
    elif n >= 2:
        regrow_frame = frames[-2]
    else:
        regrow_frame = frames[0]
    stages["regrow"] = fit_and_center_sprite(regrow_frame, box_w, box_h, anchor_bottom=False)
    return stages


def _build_custom_crop_stages(norm_key: str, frames: list[pygame.Surface], box_w: int, box_h: int) -> dict[str, pygame.Surface]:
    """需要逐格分析類別（玉米/辣椒/番茄/小麥）：不可直接套用 7 格規則"""
    n = len(frames)
    if n == 0:
        return {}

    if norm_key == "pepper":
        growth_pool = frames[:-1] if n >= 2 else frames
        m = len(growth_pool)
        raw_map = {
            "s1": growth_pool[0],
            "s2": growth_pool[min(m - 1, max(0, int(round((m - 1) * 0.30))))],
            "s3": growth_pool[min(m - 1, max(0, int(round((m - 1) * 0.60))))],
            "s4": growth_pool[min(m - 1, max(0, int(round((m - 1) * 0.82))))],
            "harvest": frames[-2] if n >= 2 else frames[-1],
            "withered": frames[-1],
        }
        return _fit_stages_map(raw_map, box_w, box_h)

    if norm_key == "corn":
        pool = frames[1:5] if n >= 7 else (frames[1:-1] if n >= 3 else frames)
        m = len(pool)
        raw_map = {
            "s1": pool[0],
            "s2": pool[min(m - 1, max(0, int(round((m - 1) * 0.33))))],
            "s3": pool[min(m - 1, max(0, int(round((m - 1) * 0.66))))],
            "s4": pool[-1],
            "harvest": frames[5] if n >= 6 else (frames[-2] if n >= 2 else frames[-1]),
            "regrow": frames[6] if n >= 7 else (pool[-1] if pool else frames[-1]),
            "withered": frames[7] if n >= 8 else frames[-1],
        }
        return _fit_stages_map(raw_map, box_w, box_h)

    if norm_key == "tomato":
        pool = frames[1:-1] if n >= 3 else frames
        m = len(pool)
        raw_map = {
            "s1": pool[0],
            "s2": pool[min(m - 1, max(0, int(round((m - 1) * 0.33))))],
            "s3": pool[min(m - 1, max(0, int(round((m - 1) * 0.66))))],
            "s4": pool[-1],
            "harvest": frames[-2] if n >= 2 else frames[-1],
            "withered": frames[-1],
        }
        return _fit_stages_map(raw_map, box_w, box_h)

    pool = frames[1:7] if norm_key == "wheat" and n >= 8 else (frames[1:6] if n >= 7 else (frames[1:] if n >= 2 else frames))
    m = len(pool)
    raw_map = {
        "s1": pool[0],
        "s2": pool[min(m - 1, max(0, int(round((m - 1) * 0.25))))],
        "s3": pool[min(m - 1, max(0, int(round((m - 1) * 0.55))))],
        "s4": pool[min(m - 1, max(0, int(round((m - 1) * 0.80))))],
        "harvest": pool[-1],
    }
    if norm_key == "wheat" and n >= 8:
        raw_map["post_harvest"] = frames[-1]
    elif norm_key != "wheat":
        raw_map["withered"] = frames[-1]
    return _fit_stages_map(raw_map, box_w, box_h)


def _build_stages_by_category(norm_key: str, frames: list[pygame.Surface], box_w: int, box_h: int) -> dict[str, pygame.Surface]:
    if norm_key in CUSTOM_ANALYSIS_CROPS:
        return _build_custom_crop_stages(norm_key, frames, box_w, box_h)
    if norm_key in REGROW_CROPS:
        return _build_regrow_stages(frames, box_w, box_h)
    return _build_direct_stages(norm_key, frames, box_w, box_h)


def find_crop_pack_dir() -> Path | None:
    for p in CROP_PACK_DIRS:
        if p.exists() and p.is_dir():
            return p
    return None


def straight_slice_sheets(asset_dir: Path, out_dir: Path):
    """相容保留介面：目前僅以解壓後的農作物包為準，不再從舊整張表切出花卉或額外作物。"""
    out_dir.mkdir(parents=True, exist_ok=True)


def load_crop_zip_sprites(tile_size: int) -> dict[str, dict[str, pygame.Surface]]:
    """僅載入壓縮檔解壓資料夾內實際存在的作物與裝飾，並補入去背雜草精靈"""
    result: dict[str, dict[str, pygame.Surface]] = {
        "weeds": {},
        "stages": {},
        "icons": {},
    }
    pack_dir = find_crop_pack_dir()
    box_w = max(16, tile_size - 16)
    box_h = max(16, tile_size - 12)
    discovered_pool: list[tuple[str, str, tuple[int, int, int], str, bool]] = []

    if pack_dir is not None:
        for crop_dir in sorted(pack_dir.iterdir()):
            if not crop_dir.is_dir() or crop_dir.name.lower() == "in development":
                continue
            raw_key = crop_dir.name.strip().lower()
            key = normalize_crop_key(raw_key)

            growth_frames: list[pygame.Surface] = []
            growth_dir = crop_dir / "growth_basic"
            if growth_dir.exists():
                pngs = sorted(growth_dir.glob("*.png"))
                if pngs:
                    sheet = pygame.image.load(str(pngs[0])).convert_alpha()
                    growth_frames = _slice_strip_frames(sheet, pngs[0].stem)

            icon_surf: pygame.Surface | None = None
            icon_dir = crop_dir / "icon"
            if icon_dir.exists():
                icon_pngs = sorted(icon_dir.glob("*.png"))
                if icon_pngs:
                    icon_sheet = pygame.image.load(str(icon_pngs[0])).convert_alpha()
                    icon_frames = _slice_strip_frames(icon_sheet, icon_pngs[0].stem)
                    if icon_frames:
                        icon_surf = fit_and_center_sprite(
                            icon_frames[-1], UNIFORM_ICON_SIZE, UNIFORM_ICON_SIZE, anchor_bottom=False
                        )

            if key in DECOR_ONLY_PLANTS or raw_key in DECOR_ONLY_PLANTS:
                if growth_frames:
                    result["weeds"][key] = fit_and_center_sprite(growth_frames[-1], box_w, box_h, anchor_bottom=False)
                elif icon_surf is not None:
                    result["weeds"][key] = fit_and_center_sprite(icon_surf, box_w, box_h, anchor_bottom=False)
                continue

            if growth_frames:
                stages = _build_stages_by_category(key, growth_frames, box_w, box_h)

                if key == "pepper":
                    seed_icon = icon_surf or fit_and_center_sprite(
                        growth_frames[0], UNIFORM_ICON_SIZE, UNIFORM_ICON_SIZE, anchor_bottom=False
                    )
                    harvest_fallback = growth_frames[-2] if len(growth_frames) >= 2 else growth_frames[-1]
                else:
                    seed_icon = fit_and_center_sprite(
                        growth_frames[0], UNIFORM_ICON_SIZE, UNIFORM_ICON_SIZE, anchor_bottom=False
                    )
                    harvest_fallback = (
                        growth_frames[-3]
                        if (key == "eggplant" and len(growth_frames) >= 3)
                        else (growth_frames[-2] if len(growth_frames) >= 2 else growth_frames[-1])
                    )

                harvest_icon = icon_surf or fit_and_center_sprite(
                    harvest_fallback, UNIFORM_ICON_SIZE, UNIFORM_ICON_SIZE, anchor_bottom=False
                )

                for k in {raw_key, key}:
                    if not k:
                        continue
                    result["stages"][k] = stages
                    result["icons"][f"seed_{k}"] = seed_icon
                    result["icons"][f"item_{k}"] = harvest_icon

                cn_name = get_crop_cn_name(key)
                discovered_pool.append((f"seed_{key}", f"{cn_name}種子", (160, 195, 110), key, False))
            elif icon_surf is not None:
                for k in {raw_key, key}:
                    if k:
                        result["icons"][f"item_{k}"] = icon_surf

    weed_sprites = load_weed_sprites(tile_size)
    if weed_sprites:
        result["weeds"].update(weed_sprites)

    SEED_DROP_POOL[:] = discovered_pool
    return result


def load_cut_plant_sprites(out_dir: Path, tile_size: int) -> dict[str, dict[str, pygame.Surface]]:
    """完全以壓縮檔內容為準，不再混入舊切圖表中的花卉或不存在作物"""
    sprites = load_crop_zip_sprites(tile_size)

    for alias, target in CROP_KEY_ALIASES.items():
        if target in sprites["stages"] and alias not in sprites["stages"]:
            sprites["stages"][alias] = sprites["stages"][target]
        elif alias in sprites["stages"] and target not in sprites["stages"]:
            sprites["stages"][target] = sprites["stages"][alias]
        for prefix in ("seed_", "item_"):
            a_key, t_key = f"{prefix}{alias}", f"{prefix}{target}"
            if t_key in sprites["icons"] and a_key not in sprites["icons"]:
                sprites["icons"][a_key] = sprites["icons"][t_key]
            elif a_key in sprites["icons"] and t_key not in sprites["icons"]:
                sprites["icons"][t_key] = sprites["icons"][a_key]

    return sprites


def build_scene_bindings(tile_size: int = TILE_SIZE, blocked: set[tuple[int, int]] | None = None) -> dict:
    """一次產出 game_scene.py 需要的雜草與作物綁定資料（不改動草地底圖）"""
    export_transparent_weed()
    sprites = load_cut_plant_sprites(CUT_SPRITES_DIR, tile_size)
    weeds = generate_sparse_weed_positions(blocked=blocked)
    crop_keys = sorted(sprites["stages"].keys())

    hotbar_slots: list[dict] = []
    for item_id, label, color, crop_key, is_regrow in SEED_DROP_POOL:
        hotbar_slots.append({
            "item_id": item_id,
            "crop_key": crop_key,
            "label": label,
            "color": color,
            "is_regrow": is_regrow,
            "icon": sprites["icons"].get(item_id),
        })

    return {
        "sprites": sprites,
        "weeds": weeds,
        "crop_keys": crop_keys,
        "hotbar_slots": hotbar_slots,
    }


if __name__ == "__main__":
    pygame.init()
    pygame.display.set_mode((1, 1), pygame.NOFRAME)
    pack_dir = find_crop_pack_dir()
    exported = export_transparent_weed()
    sprites = load_crop_zip_sprites(TILE_SIZE)
    weeds = generate_sparse_weed_positions()
    print(f"作物包路徑：{pack_dir}")
    print(f"透明雜草輸出：{exported}")
    print(f"weeds ({len(sprites['weeds'])})：{sorted(sprites['weeds'].keys())}")
    print(f"stages ({len(sprites['stages'])})：{sorted(sprites['stages'].keys())}")
    print(f"icons ({len(sprites['icons'])})：{sorted(sprites['icons'].keys())}")
    print(f"sparse weeds ({len(weeds)})：前 5 筆 {weeds[:5]}")
    pygame.quit()
