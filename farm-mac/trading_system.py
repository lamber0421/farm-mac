# -*- coding: utf-8 -*-
"""橡樹小遊戲交易系統：商人 NPC、每日市場、五張訂單與交易介面。"""
from __future__ import annotations
import json
import random
from pathlib import Path
import pygame

CROPS = {
    "bamboo": ("竹子", 12), "beetroot": ("甜菜根", 14), "berry": ("莓果", 18),
    "broccoli": ("花椰菜", 22), "carrot": ("胡蘿蔔", 10), "cauliflower": ("白花椰菜", 20),
    "celery": ("芹菜", 13), "corn": ("玉米", 16), "eggplant": ("茄子", 19),
    "grape": ("葡萄", 24), "leek": ("韭蔥", 15), "lettuce": ("生菜", 9),
    "onion": ("洋蔥", 11), "pepper": ("辣椒", 21), "potato": ("馬鈴薯", 12),
    "pumpkin": ("南瓜", 28), "radish": ("蘿蔔", 10), "tomato": ("番茄", 15),
    "wheat": ("小麥", 5),
}
MARKET_MULTIPLIERS = (0.70, 0.85, 1.0, 1.15, 1.30)

# 種子解鎖等級：依已確認的 Lv.1～30 成長節奏安排。
SEED_UNLOCK_LEVELS = {
    "wheat": 1, "carrot": 2, "radish": 3,
    "lettuce": 4, "potato": 5, "onion": 6,
    "beetroot": 7, "celery": 8, "bamboo": 9,
    "corn": 10, "tomato": 11, "leek": 12,
    "berry": 13, "eggplant": 14, "grape": 15,
    "pepper": 16, "cauliflower": 19, "broccoli": 20,
    "pumpkin": 26,
}

def seed_unlock_level(crop_key):
    return SEED_UNLOCK_LEVELS.get(str(crop_key), 99)

def seed_base_price(crop_key):
    # 種子基礎價以作物基礎收購價的 3 倍作為初始平衡值，之後可逐項調整。
    return max(5, int(CROPS.get(crop_key, ("", 5))[1]) * 3)

def seed_discount(level):
    level = int(level)
    if level >= 26: return 0.25
    if level >= 21: return 0.20
    if level >= 16: return 0.15
    if level >= 11: return 0.10
    if level >= 6: return 0.05
    return 0.0



def _item_stacks(inventory):
    for stack in inventory.hotbar:
        if stack is not None:
            yield stack
    for row in inventory.main_grid:
        for stack in row:
            if stack is not None:
                yield stack


class TradingSystem:
    def __init__(self, tile_size=64, world_width=2304, world_height=2432):
        self.tile_size = tile_size
        self.npc_pos = pygame.Vector2(world_width - tile_size * 5.0, tile_size * 3.7)
        self.open = False
        self.tab = "sell"
        self.selected_crop = "wheat"
        self.quantity = 1
        self.message = ""
        self.message_timer = 0.0
        self.last_day = 1
        self.market = {}
        self.history = {k: [] for k in CROPS}
        self.today_sold = {k: 0 for k in CROPS}
        self.orders = []
        self.unlocked_crops = {"wheat"}
        self._buttons = []
        self._crop_rows = []
        self._qty_minus = self._qty_plus = self._sell_button = None
        self._qty_input_rect = None
        self._qty_input_active = False
        self._order_deliver_buttons = []
        self._init_market(1)
        self._claim_buttons = []
        self._seed_rows = []
        self.item_factory = None

    def _init_market(self, day):
        rng = random.Random(9000 + int(day))
        for key, (_, base) in CROPS.items():
            mult = rng.choice(MARKET_MULTIPLIERS)
            self.market[key] = max(1, int(round(base * mult)))
            self.history.setdefault(key, [])
            self.today_sold.setdefault(key, 0)
        self.last_day = int(day)
        self._generate_orders(day, 1, self.unlocked_crops)

    def _generate_orders(self, day, farming_level=1, unlocked=None):
        unlocked = sorted(unlocked if unlocked is not None else self.unlocked_crops)
        if not unlocked:
            unlocked = ["wheat"]
        rng = random.Random(12000 + int(day) * 97 + int(farming_level))
        self.orders = []
        kinds = ("簡單", "普通", "困難")
        level_factor = 1.0 + max(0, int(farming_level) - 1) * 0.055
        for idx, kind in enumerate(kinds):
            count_types = 1 if idx == 0 else (2 if idx == 1 else rng.choice((2, 3)))
            selected = rng.sample(unlocked, min(count_types, len(unlocked)))
            needs = {}
            for crop in selected:
                lo, hi = ((3, 7) if idx == 0 else (6, 13) if idx == 1 else (10, 20))
                needs[crop] = max(1, int(rng.randint(lo, hi) * level_factor))
            raw = sum(CROPS[k][1] * v for k, v in needs.items())
            bonus = (1.15, 1.5, 1.8)[idx]
            reward = max(10, int(raw * bonus))
            self.orders.append({"id": f"{day}-{idx}", "kind": kind, "needs": needs,
                                "delivered": {k: 0 for k in needs}, "reward": reward,
                                "claimed": False, "complete": False})

    def sync_unlocked(self, inventory, farm_grid=None):
        for stack in _item_stacks(inventory):
            crop = None
            if stack.category == "seed":
                crop = stack.extra.get("crop")
                if not crop and stack.item_id.startswith("seed_"):
                    crop = stack.item_id[5:]
            elif stack.category == "crop" and stack.item_id.startswith("item_"):
                crop = stack.item_id[5:]
            if crop in CROPS:
                self.unlocked_crops.add(crop)
        if farm_grid is not None:
            for row in farm_grid.plots:
                for plot in row:
                    if plot.crop_type in CROPS:
                        self.unlocked_crops.add(plot.crop_type)
        # 同步解鎖只更新可用作物，不重建訂單，避免升級時清除已交付進度。

    def advance_day(self, day, farming_level=1, unlocked=None):
        day = int(day)
        if day <= self.last_day:
            return
        for key in CROPS:
            old = self.history.setdefault(key, [])
            old.append(int(self.today_sold.get(key, 0)))
            self.history[key] = old[-7:]
            recent = sum(self.history[key])
            base = CROPS[key][1]
            # 供應量增加會壓低隔日價格；七日未出售則逐步恢復。
            supply_factor = max(0.30, min(1.12, 1.0 - recent / 260.0))
            rng = random.Random(day * 313 + sum(ord(c) for c in key))
            market_factor = rng.choice(MARKET_MULTIPLIERS)
            self.market[key] = max(1, int(round(base * market_factor * supply_factor)))
            self.today_sold[key] = 0
        self.last_day = day
        self._generate_orders(day, farming_level, unlocked if unlocked is not None else self.unlocked_crops)

    def record_sale(self, crop, amount):
        if crop in self.today_sold:
            self.today_sold[crop] = int(self.today_sold.get(crop, 0)) + int(amount)

    def _find_crop(self, inventory, crop):
        target = f"item_{crop}"
        return [s for s in _item_stacks(inventory) if s.item_id == target and s.category == "crop"]

    def crop_count(self, inventory, crop):
        return sum(s.count for s in self._find_crop(inventory, crop))

    def _take_crop(self, inventory, crop, amount):
        stacks = self._find_crop(inventory, crop)
        if sum(s.count for s in stacks) < amount:
            return False
        left = amount
        for stack in stacks:
            take = min(stack.count, left)
            stack.count -= take
            left -= take
            if left <= 0:
                break
        inventory.hotbar = [s if s is None or s.count > 0 else None for s in inventory.hotbar]
        for row in inventory.main_grid:
            for i, s in enumerate(row):
                if s is not None and s.count <= 0:
                    row[i] = None
        return True

    @staticmethod
    def _add_copper(inventory, amount):
        total = inventory.gold * 10000 + inventory.silver * 100 + inventory.copper + int(amount)
        inventory.gold, rem = divmod(total, 10000)
        inventory.silver, inventory.copper = divmod(rem, 100)

    @staticmethod
    def _text(screen, font, text, pos, color=(35, 35, 35)):
        screen.blit(font.render(str(text), True, color), pos)

    def _notify(self, text):
        self.message = str(text)
        self.message_timer = 2.4

    def interact(self, player_pos):
        return pygame.Vector2(player_pos).distance_to(self.npc_pos) <= self.tile_size * 2.0

    def handle_event(self, event, inventory, day, farming_level=1):
        if not self.open:
            return False
        if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
            self.open = False
            self._qty_input_active = False
            return True
        if event.type == pygame.KEYDOWN and self._qty_input_active:
            if event.key == pygame.K_BACKSPACE:
                self.quantity = max(1, int(str(self.quantity)[:-1] or "0"))
                return True
            if event.unicode and event.unicode.isdigit():
                self.quantity = max(1, min(999999, int(str(self.quantity) + event.unicode)))
                return True
            if event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                self._qty_input_active = False
                return True
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            pos = event.pos
            for rect, tab in self._buttons:
                if rect.collidepoint(pos):
                    self.tab = tab
                    self._qty_input_active = False
                    return True
            for rect, crop in self._crop_rows:
                if rect.collidepoint(pos):
                    self.selected_crop = crop
                    self._qty_input_active = False
                    self.quantity = max(1, min(self.crop_count(inventory, crop), self.quantity))
                    return True
            if self.tab == "sell":
                if self._qty_input_rect and self._qty_input_rect.collidepoint(pos):
                    self._qty_input_active = True
                    return True
                self._qty_input_active = False
                if self._qty_minus and self._qty_minus.collidepoint(pos):
                    self.quantity = max(1, self.quantity - 1); return True
                if self._qty_plus and self._qty_plus.collidepoint(pos):
                    self.quantity = min(max(1, self.crop_count(inventory, self.selected_crop)), self.quantity + 1); return True
                if self._sell_button and self._sell_button.collidepoint(pos):
                    available = self.crop_count(inventory, self.selected_crop)
                    amount = min(max(1, self.quantity), available)
                    if amount <= 0:
                        self._notify("沒有可出售的作物")
                    elif self._take_crop(inventory, self.selected_crop, amount):
                        income = self.market[self.selected_crop] * amount
                        self._add_copper(inventory, income)
                        self.record_sale(self.selected_crop, amount)
                        self.quantity = max(1, min(amount, self.crop_count(inventory, self.selected_crop)))
                        self._notify(f"出售 {amount} 個，獲得 {income} 銅幣")
                    return True
            if self.tab == "orders":
                self._qty_input_active = False
                for rect, order_index, _crop in self._order_deliver_buttons:
                    if rect.collidepoint(pos):
                        order = self.orders[order_index]
                        if order.get("complete") or order.get("claimed"):
                            return True
                        # 每張訂單必須一次備齊所有品項；不足時不扣除任何物品。
                        missing = []
                        for crop, required in order["needs"].items():
                            already = int(order.get("delivered", {}).get(crop, 0))
                            remaining = max(0, int(required) - already)
                            if self.crop_count(inventory, crop) < remaining:
                                missing.append(f"{CROPS[crop][0]} {remaining}")
                        if missing:
                            self._notify("數量不足：" + "、".join(missing))
                            return True
                        # 先確認全部足夠，再逐項扣除，避免只交出部分材料。
                        for crop, required in order["needs"].items():
                            already = int(order.get("delivered", {}).get(crop, 0))
                            amount = max(0, int(required) - already)
                            if amount and not self._take_crop(inventory, crop, amount):
                                self._notify("數量不足")
                                return True
                            if amount:
                                self.record_sale(crop, amount)
                            order.setdefault("delivered", {})[crop] = int(required)
                        order["complete"] = True
                        self._notify("訂單交付完成，請領取獎勵")
                        return True
                for rect, order_index, _ in self._claim_buttons:
                    if rect.collidepoint(pos):
                        order = self.orders[order_index]
                        if order["complete"] and not order["claimed"]:
                            self._add_copper(inventory, order["reward"])
                            order["claimed"] = True
                            self._notify(f"領取訂單獎勵：{order['reward']} 銅幣")
                        return True
            if self.tab == "seeds":
                for rect, crop in self._seed_rows:
                    if rect.collidepoint(pos):
                        unlock = seed_unlock_level(crop)
                        if int(farming_level) < unlock:
                            self._notify(f"需要耕作 Lv.{unlock} 才能購買")
                            return True
                        seed_id = f"seed_{crop}"
                        name = f"{CROPS[crop][0]}種子"
                        price = max(1, int(round(seed_base_price(crop) * (1.0 - seed_discount(farming_level)))))
                        total = inventory.gold * 10000 + inventory.silver * 100 + inventory.copper
                        if total < price:
                            self._notify("銅幣不足")
                            return True
                        return self._buy_seed(inventory, crop, price)
            return True
        return True

    def _buy_seed(self, inventory, crop, price):
        if self.item_factory is None:
            self._notify("種子物品尚未初始化")
            return True
        seed_id = f"seed_{crop}"
        stack = self.item_factory(seed_id, f"{CROPS[crop][0]}種子", 1, (160, 195, 110), "seed", "種", {"crop": crop})
        if not inventory.add_item(stack):
            self._notify("背包已滿")
            return True
        self._add_copper(inventory, -price)
        self.unlocked_crops.add(crop)
        self._notify(f"購買 {CROPS[crop][0]}種子 -{price} 銅幣")
        return True

    def draw_npc(self, screen, cam_x, cam_y, font, near=False, tick=0):
        x, y = int(self.npc_pos.x - cam_x), int(self.npc_pos.y - cam_y)
        bob = int(2 * __import__('math').sin(tick * 0.004))
        body = pygame.Rect(x - 13, y - 26 + bob, 26, 31)
        pygame.draw.ellipse(screen, (245, 205, 45), body)
        pygame.draw.ellipse(screen, (185, 135, 25), body, 2)
        pygame.draw.circle(screen, (35, 30, 25), (x - 5, y - 13 + bob), 2)
        pygame.draw.circle(screen, (35, 30, 25), (x + 5, y - 13 + bob), 2)
        pygame.draw.arc(screen, (80, 45, 25), (x - 5, y - 12 + bob, 10, 7), 0.2, 2.9, 1)
        pygame.draw.ellipse(screen, (80, 60, 35), (x - 9, y + 3 + bob, 7, 4))
        pygame.draw.ellipse(screen, (80, 60, 35), (x + 2, y + 3 + bob, 7, 4))
        if near:
            label = font.render("F 交易", True, (255, 255, 255))
            bg = pygame.Rect(x - label.get_width() // 2 - 7, y - 58 + bob, label.get_width() + 14, 24)
            pygame.draw.rect(screen, (20, 20, 20), bg, border_radius=4)
            pygame.draw.rect(screen, (245, 210, 80), bg, 1, border_radius=4)
            screen.blit(label, label.get_rect(center=bg.center))

    def draw(self, screen, inventory, font, small_font, currency_icons=None, farming_level=1):
        if not self.open:
            return
        self._buttons, self._crop_rows, self._order_deliver_buttons, self._claim_buttons = [], [], [], []
        self._seed_rows = []
        self._qty_minus = self._qty_plus = self._sell_button = None
        dim = pygame.Surface(screen.get_size(), pygame.SRCALPHA); dim.fill((0, 0, 0, 145)); screen.blit(dim, (0, 0))
        panel = pygame.Rect(180, 65, 920, 590)
        pygame.draw.rect(screen, (195, 195, 195), panel, border_radius=5)
        pygame.draw.rect(screen, (65, 65, 65), panel, 3, border_radius=5)
        pygame.draw.line(screen, (255, 255, 255), (panel.x+4,panel.y+4), (panel.right-4,panel.y+4), 3)
        self._text(screen, font, "農場交易所", (panel.x+22,panel.y+14))
        for idx, (tab, label) in enumerate((("sell","出售農作物"),("orders","每日訂單"),("market","市場行情"),("seeds","購買種子"))):
            r = pygame.Rect(panel.x+22+idx*160, panel.y+55, 150, 34)
            self._buttons.append((r,tab)); pygame.draw.rect(screen,(170,160,125) if self.tab==tab else (135,135,135),r)
            pygame.draw.rect(screen,(50,50,50),r,2); t=small_font.render(label,True,(25,25,25)); screen.blit(t,t.get_rect(center=r.center))
        if self.tab == "sell":
            x0,y0=panel.x+24,panel.y+110
            self._text(screen,font,"選擇要出售的農作物",(x0,y0))
            crops=list(CROPS)
            for i,key in enumerate(crops):
                col,row=i%5,i//5
                r=pygame.Rect(x0+col*130,y0+35+row*66,120,56)
                self._crop_rows.append((r,key)); pygame.draw.rect(screen,(205,190,140) if key==self.selected_crop else (150,150,150),r)
                pygame.draw.rect(screen,(65,65,65),r,2)
                name=CROPS[key][0]; qty=self.crop_count(inventory,key)
                self._text(screen,small_font,name,(r.x+7,r.y+6))
                self._text(screen,small_font,f"持有 {qty}",(r.x+7,r.y+31),(55,55,55))
            info=pygame.Rect(panel.x+24,panel.y+420,872,112); pygame.draw.rect(screen,(165,165,165),info); pygame.draw.rect(screen,(70,70,70),info,2)
            key=self.selected_crop; have=self.crop_count(inventory,key); price=self.market.get(key,CROPS[key][1]); self.quantity=max(1,min(max(1,have),self.quantity))
            self._text(screen,font,f"{CROPS[key][0]}　收購價：{price} 銅幣 / 個　持有：{have}",(info.x+15,info.y+12))
            self._qty_minus=pygame.Rect(info.x+15,info.y+57,38,34); self._qty_plus=pygame.Rect(info.x+105,info.y+57,38,34)
            for r,label in ((self._qty_minus,"−"),(self._qty_plus,"+")):
                pygame.draw.rect(screen,(130,130,130),r); pygame.draw.rect(screen,(45,45,45),r,2)
                glyph_font = pygame.font.Font(None, 25)
                glyph = glyph_font.render(label, True, (15,15,15))
                screen.blit(glyph,glyph.get_rect(center=r.center))
            self._qty_input_rect = pygame.Rect(info.x+57, info.y+57, 40, 34)
            pygame.draw.rect(screen, (245,245,225), self._qty_input_rect)
            pygame.draw.rect(screen, (45,45,45) if self._qty_input_active else (100,100,100), self._qty_input_rect, 2)
            qty_label = small_font.render(str(self.quantity), True, (25,25,25))
            screen.blit(qty_label, qty_label.get_rect(center=self._qty_input_rect.center))
            self._text(screen,font,f"預計收入：{price*self.quantity} 銅幣",(info.x+165,info.y+62))
            self._sell_button=pygame.Rect(info.right-155,info.y+54,135,42); pygame.draw.rect(screen,(190,170,100),self._sell_button); pygame.draw.rect(screen,(50,50,50),self._sell_button,2); t=font.render("出售",True,(25,25,25)); screen.blit(t,t.get_rect(center=self._sell_button.center))
        elif self.tab == "orders":
            self._qty_input_rect = None
            y=panel.y+112
            for i,order in enumerate(self.orders[:3]):
                r=pygame.Rect(panel.x+22,y+i*140,876,124); pygame.draw.rect(screen,(165,165,165),r); pygame.draw.rect(screen,(70,70,70),r,2)
                self._text(screen,font,f"{order['kind']}訂單　獎勵 {order['reward']} 銅幣",(r.x+10,r.y+5))
                desc=[]
                for crop,need in order['needs'].items():
                    done=order['delivered'].get(crop,0); desc.append(f"{CROPS[crop][0]} {done}/{need}")
                self._text(screen,small_font,"、".join(desc),(r.x+10,r.y+50))
                if order['complete'] and not order['claimed']:
                    b=pygame.Rect(r.right-150,r.y+42,132,42); self._claim_buttons.append((b,i,None)); label="領取獎勵"
                elif not order['complete']:
                    b=pygame.Rect(r.right-150,r.y+42,132,42); label="一鍵交付"
                    self._order_deliver_buttons.append((b,i,None))
                else:
                    b=pygame.Rect(r.right-150,r.y+42,132,42); label="已領取"
                pygame.draw.rect(screen,(185,165,105),b); pygame.draw.rect(screen,(50,50,50),b,2); t=small_font.render(label,True,(20,20,20)); screen.blit(t,t.get_rect(center=b.center))
        elif self.tab == "market":
            y=panel.y+110
            self._text(screen,font,"今日收購行情",(panel.x+24,y))
            for i,key in enumerate(CROPS):
                col,row=i%3,i//3; r=pygame.Rect(panel.x+24+col*285,y+42+row*58,270,48)
                pygame.draw.rect(screen,(155,155,155),r); pygame.draw.rect(screen,(75,75,75),r,1)
                self._text(screen,small_font,f"{CROPS[key][0]}　{self.market.get(key,0)} 銅幣",(r.x+10,r.y+14))
        elif self.tab == "seeds":
            discount = seed_discount(farming_level)
            self._text(screen, font, f"種子商店　耕作 Lv.{farming_level}　折扣 {int(discount*100)}%", (panel.x+24,panel.y+108))
            available = [k for k in CROPS if seed_unlock_level(k) <= int(farming_level)]
            locked = [k for k in CROPS if seed_unlock_level(k) > int(farming_level)]
            rows = available + locked
            for i,key in enumerate(rows):
                col,row=i%3,i//3
                r=pygame.Rect(panel.x+24+col*285,panel.y+145+row*62,270,52)
                unlocked = seed_unlock_level(key) <= int(farming_level)
                pygame.draw.rect(screen,(190,185,145) if unlocked else (125,125,125),r)
                pygame.draw.rect(screen,(65,65,65),r,1)
                price=max(1,int(round(seed_base_price(key)*(1.0-discount))))
                label=f"{CROPS[key][0]}種子　{price} 銅幣" if unlocked else f"{CROPS[key][0]}種子　Lv.{seed_unlock_level(key)} 解鎖"
                self._text(screen,small_font,label,(r.x+9,r.y+8))
                if unlocked:
                    self._text(screen,small_font,"點擊購買 1 個",(r.x+9,r.y+30),(35,85,35))
                    self._seed_rows.append((r,key))
        if self.message_timer>0:
            t=small_font.render(self.message,True,(30,90,35)); screen.blit(t,t.get_rect(center=(panel.centerx,panel.bottom-20)))
        hint=small_font.render("ESC 關閉交易介面",True,(45,45,45)); screen.blit(hint,(panel.right-hint.get_width()-16,panel.y+17))

    def to_dict(self):
        return {"last_day":self.last_day,"market":self.market,"history":self.history,
                "today_sold":self.today_sold,"orders":self.orders,"unlocked_crops":sorted(self.unlocked_crops)}

    def load_from_dict(self,data):
        if not isinstance(data,dict): return
        self.last_day=int(data.get("last_day",1))
        self.market={k:max(1,int(v)) for k,v in data.get("market",{}).items() if k in CROPS}
        self.history={k:list(data.get("history",{}).get(k,[]))[-7:] for k in CROPS}
        self.today_sold={k:max(0,int(data.get("today_sold",{}).get(k,0))) for k in CROPS}
        self.orders=list(data.get("orders",[]))
        self.unlocked_crops={k for k in data.get("unlocked_crops",["wheat"]) if k in CROPS} or {"wheat"}
        for k,(_,base) in CROPS.items(): self.market.setdefault(k,base)
