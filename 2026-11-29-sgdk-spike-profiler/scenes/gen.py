#!/usr/bin/env python3
"""Writes the six test scenes (scenes/<name>/src/main.c): the same small "game" (40 objects that move, bounce and
score against a player that moves on its own) plus one periodic job per scene that makes some game loops late.
The job is the known cause of the slowdown (truth.json); nothing in the code marks it. No pad input is needed.

usage: gen.py
"""
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent

SKELETON = r"""#include <genesis.h>

#define NOBJ 40
#define W 40
#define H 28

typedef struct { s16 x, y, vx, vy; u16 ch; } Obj;

static Obj obj[NOBJ];
static s16 px = 160, py = 112;
static u32 seed = 1;
static u32 score, hi = 50000;
static u16 tick, hits;
@DECL@
static u16 rnd(void)
{
    seed = seed * 1103515245 + 12345;
    return (u16)(seed >> 16);
}

static void put(u16 x, u16 y, char c)
{
    VDP_setTileMapXY(BG_A, TILE_ATTR_FULL(PAL0, 0, 0, 0, TILE_FONT_INDEX + c - 32), x, y);
}

static void init_objs(void)
{
    u16 i;
    for (i = 0; i < NOBJ; i++)
    {
        obj[i].x = (rnd() % (W * 8 - 16)) + 8;
        obj[i].y = (rnd() % (H * 8 - 32)) + 16;
        obj[i].vx = (rnd() & 7) - 4;
        obj[i].vy = (rnd() & 7) - 4;
        if (obj[i].vx == 0) obj[i].vx = 1;
        obj[i].ch = 'a' + (i % 26);
    }
}

static void move_player(void)
{
    u16 t = tick & 255;
    px = 40 + (t < 128 ? t : 255 - t) * 2;
    py = 40 + ((tick >> 1) & 127);
}

static void update_objs(void)
{
    u16 i;
    for (i = 0; i < NOBJ; i++)
    {
        Obj *o = &obj[i];
        s32 dx, dy, d2;
        put(o->x >> 3, o->y >> 3, ' ');
        o->x += o->vx;
        o->y += o->vy;
        if (o->x < 8 || o->x > W * 8 - 16) o->vx = -o->vx;
        if (o->y < 16 || o->y > H * 8 - 16) o->vy = -o->vy;
        dx = o->x - px;
        dy = o->y - py;
        d2 = dx * dx + dy * dy;
        if (d2 < 256) { hits++; score += 10; }
        score += d2 / 4096;
        put(o->x >> 3, o->y >> 3, o->ch);
    }
}

@JOB@
int main(bool hard)
{
    init_objs();
@INIT@    VDP_drawText("SCORE", 1, 0);
    while (TRUE)
    {
        put(px >> 3, py >> 3, ' ');
        move_player();
        update_objs();
        put(px >> 3, py >> 3, '@');
@CALL@        if (score > hi) hi = score;
        tick++;
        SYS_doVBlankProcess();
    }
    return 0;
}
"""

SCENES = {
    # a status panel printed with sprintf every second
    "panel": dict(
        decl="static char line[40];\n",
        job=r"""static void draw_panel(void)
{
    u16 i;
    sprintf(line, "SCORE %8lu HI %8lu", score, hi);
    VDP_drawText(line, 1, 0);
    for (i = 0; i < 12; i++)
    {
        sprintf(line, "%2u X%5ld Y%5ld", i, (s32)obj[i].x * 1000L / 8, (s32)obj[i].y * 1000L / 8);
        VDP_drawText(line, 22, 2 + i);
    }
}
""",
        init="",
        call="        if (tick % 60 == 0) draw_panel();\n",
        truth=dict(function="draw_panel", every=60, what="sprintf with 32-bit numbers and 32-bit divisions")),
    # a new wave aimed at the player every 1.5 seconds
    "wave": dict(
        decl="",
        job=r"""static u16 isqrt(u32 v)
{
    u32 r = 0, bit = 1UL << 30;
    while (bit > v) bit >>= 2;
    while (bit)
    {
        if (v >= r + bit) { v -= r + bit; r = (r >> 1) + bit; }
        else r >>= 1;
        bit >>= 2;
    }
    return (u16)r;
}

static void spawn_wave(void)
{
    u16 i;
    for (i = 0; i < NOBJ; i++)
    {
        s32 dx = px - obj[i].x, dy = py - obj[i].y;
        s32 len = isqrt(dx * dx + dy * dy);
        if (len == 0) len = 1;
        obj[i].vx = (s16)((dx * 4) / len);
        obj[i].vy = (s16)((dy * 4) / len);
        if (obj[i].vx == 0) obj[i].vx = 1;
    }
}
""",
        init="",
        call="        if (tick % 90 == 45) spawn_wave();\n",
        truth=dict(function="spawn_wave", every=90, what="integer sqrt and two s32 divisions per object")),
    # draw order sorted by y every half second
    "sort": dict(
        decl="static u8 order[NOBJ];\n",
        job=r"""static void sort_by_y(void)
{
    u16 i, j;
    for (i = 0; i < NOBJ; i++) order[i] = i;
    for (i = 0; i < NOBJ; i++)
        for (j = 0; j + 1 < NOBJ - i; j++)
            if ((s32)obj[order[j]].y * W + obj[order[j]].x > (s32)obj[order[j + 1]].y * W + obj[order[j + 1]].x)
            {
                u8 t = order[j];
                order[j] = order[j + 1];
                order[j + 1] = t;
            }
    for (i = 0; i < NOBJ; i++) put(obj[order[i]].x >> 3, obj[order[i]].y >> 3, obj[order[i]].ch);
}
""",
        init="",
        call="        if (tick % 30 == 7) sort_by_y();\n",
        truth=dict(function="sort_by_y", every=30, what="bubble sort with 32-bit keys computed in the comparison")),
    # the whole background redrawn every 2 seconds
    "redraw": dict(
        decl="",
        job=r"""static void redraw_border(u16 phase)
{
    u16 x, y;
    for (y = 1; y < H; y++)
        for (x = 0; x < W; x++)
            if (x == 0 || y == 1 || x == W - 1 || y == H - 1)
                put(x, y, (x + y + phase) & 1 ? '#' : '+');
            else if (((x + y) & 7) == 0)
                put(x, y, '.');
}
""",
        init="",
        call="        if (tick % 120 == 20) redraw_border(tick >> 7);\n",
        truth=dict(function="redraw_border", every=120, what="1,080 VDP_setTileMapXY calls over the whole plane")),
    # a breadth-first path for the player every 0.75 seconds
    "path": dict(
        decl="static u8 dist[H][W];\nstatic u16 queue[W * H];\nstatic u16 path_len;\n",
        job=r"""static void find_path(void)
{
    u16 head = 0, tail = 0, x, y;
    u16 tx = obj[0].x >> 3, ty = obj[0].y >> 3;
    memset(dist, 0xFF, sizeof(dist));
    dist[py >> 3][px >> 3] = 0;
    queue[tail++] = (py >> 3) * W + (px >> 3);
    while (head < tail)
    {
        u16 c = queue[head++];
        y = c / W;
        x = c % W;
        if (x == tx && y == ty) break;
        if (x > 0 && dist[y][x - 1] == 0xFF) { dist[y][x - 1] = dist[y][x] + 1; queue[tail++] = c - 1; }
        if (x < W - 1 && dist[y][x + 1] == 0xFF) { dist[y][x + 1] = dist[y][x] + 1; queue[tail++] = c + 1; }
        if (y > 2 && dist[y - 1][x] == 0xFF) { dist[y - 1][x] = dist[y][x] + 1; queue[tail++] = c - W; }
        if (y < H - 1 && dist[y + 1][x] == 0xFF) { dist[y + 1][x] = dist[y][x] + 1; queue[tail++] = c + W; }
    }
    path_len = dist[ty][tx];
}
""",
        init="",
        call="        if (tick % 45 == 30) find_path();\n",
        truth=dict(function="find_path", every=45, what="BFS over the 40x28 grid with / and % by 40 per cell")),
    # an "autosave" checksum every 100 frames
    "save": dict(
        decl="static u8 save_buf[512];\n",
        job=r"""static void autosave(void)
{
    u16 i, b;
    u16 crc = 0xFFFF;
    memcpy(save_buf, obj, sizeof(obj));
    memcpy(save_buf + sizeof(obj), &score, 4);
    for (i = 0; i < sizeof(save_buf); i++)
    {
        crc ^= (u16)save_buf[i] << 8;
        for (b = 0; b < 8; b++)
            crc = (crc & 0x8000) ? (crc << 1) ^ 0x1021 : crc << 1;
    }
    put(38, 0, "0123456789ABCDEF"[crc & 15]);
}
""",
        init="",
        call="        if (tick % 100 == 50) autosave();\n",
        truth=dict(function="autosave", every=100, what="bitwise CRC-16 over 512 bytes")),
}


def main():
    truth = {}
    for name, s in SCENES.items():
        code = (SKELETON.replace("@DECL@", s["decl"]).replace("@JOB@", s["job"]).replace("@INIT@", s["init"])
                .replace("@CALL@", s["call"]))
        d = HERE / name / "src"
        d.mkdir(parents=True, exist_ok=True)
        (d / "main.c").write_text(code)
        truth[name] = s["truth"]
    (HERE / "truth.json").write_text(json.dumps(truth, indent=1) + "\n")
    print("wrote", ", ".join(SCENES))


if __name__ == "__main__":
    main()
