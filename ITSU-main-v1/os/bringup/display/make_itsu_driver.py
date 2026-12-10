"""Derive panel-itsu-st7703.c from mainline panel-sitronix-st7703.c (v6.18):
 - rename the driver so it does not clash with an in-tree module
 - add compatible "itsu,xc040-st7703" (720x720, 4 lanes, RGB30 init sequence)
 - read and log DCS ID registers in enable() before the init sequence
 - module params: noinit=1 skips the vendor init (only sleep-out + display-on)
"""
import sys

src, dst = sys.argv[1], sys.argv[2]
s = open(src).read()

def sub(old, new, count=1):
    global s
    assert s.count(old) >= 1, f"pattern not found: {old[:60]!r}"
    s = s.replace(old, new, count)

# module params + ID dump helper, inserted before st7703_enable()
sub("static int st7703_enable(struct drm_panel *panel)\n",
r'''static bool noinit;
module_param(noinit, bool, 0644);
MODULE_PARM_DESC(noinit, "skip vendor init sequence (only exit-sleep + display-on)");

static void itsu_dump_ids(struct st7703 *ctx, struct mipi_dsi_device *dsi)
{
	static const u8 regs[] = { 0xda, 0xdb, 0xdc, 0x0a, 0x0c };
	u8 buf[4];
	int i, ret;

	memset(buf, 0, sizeof(buf));
	ret = mipi_dsi_dcs_read(dsi, 0x04, buf, 3);	/* RDDID */
	dev_info(ctx->dev, "ITSU RDDID(04): ret=%d %02x %02x %02x\n", ret, buf[0], buf[1], buf[2]);
	for (i = 0; i < ARRAY_SIZE(regs); i++) {
		buf[0] = 0;
		ret = mipi_dsi_dcs_read(dsi, regs[i], buf, 1);
		dev_info(ctx->dev, "ITSU DCS read %02x: ret=%d val=%02x\n", regs[i], ret, buf[0]);
	}
}

static void itsu_dump_status(struct st7703 *ctx, struct mipi_dsi_device *dsi, const char *when)
{
	static const u8 regs[] = { 0x0a, 0x0b, 0x0c, 0x0d, 0x0e, 0x0f };
	u8 v[ARRAY_SIZE(regs)];
	int i, ret = 0;

	for (i = 0; i < ARRAY_SIZE(regs); i++) {
		v[i] = 0;
		ret |= mipi_dsi_dcs_read(dsi, regs[i], &v[i], 1) < 0;
	}
	dev_info(ctx->dev, "ITSU %s: 0A=%02x [booster=%d sleepout=%d disp_on=%d] 0B=%02x 0C=%02x 0D=%02x 0E=%02x 0F=%02x%s\n",
		 when, v[0], !!(v[0] & 0x80), !!(v[0] & 0x10), !!(v[0] & 0x04),
		 v[1], v[2], v[3], v[4], v[5], ret ? " (some reads failed)" : "");
}

static int st7703_enable(struct drm_panel *panel)
''')

# dump power-mode/status after display-on
sub("	mipi_dsi_dcs_set_display_on_multi(&dsi_ctx);\n\n	if (!dsi_ctx.accum_err)\n		dev_dbg(ctx->dev, \"Panel init sequence done\\n\");\n",
    "	mipi_dsi_dcs_set_display_on_multi(&dsi_ctx);\n	mipi_dsi_msleep(&dsi_ctx, 20);\n	itsu_dump_status(ctx, dsi, \"post-enable\");\n\n	if (!dsi_ctx.accum_err)\n		dev_dbg(ctx->dev, \"Panel init sequence done\\n\");\n")

# call ID dump + honour noinit inside enable()
sub("	ctx->desc->init_sequence(&dsi_ctx);\n",
"""	itsu_dump_ids(ctx, dsi);
	if (noinit)
		dev_info(ctx->dev, "ITSU noinit=1: skipping vendor init sequence\\n");
	else
		ctx->desc->init_sequence(&dsi_ctx);
	dev_info(ctx->dev, "ITSU init done, accum_err=%d\\n", dsi_ctx.accum_err);
""")

# compatible for our panel (reuse the 4" 720x720 RGB30 description)
sub('	{ .compatible = "powkiddy,rgb30-panel", .data = &rgb30panel_desc },\n',
    '	{ .compatible = "powkiddy,rgb30-panel", .data = &rgb30panel_desc },\n'
    '	{ .compatible = "itsu,xc040-st7703", .data = &rgb30panel_desc },\n')

# unique driver name
sub('#define DRV_NAME "panel-sitronix-st7703"', '#define DRV_NAME "panel-itsu-st7703"')

open(dst, "w").write(s)
print("wrote", dst)

# ---------------------------------------------------------------------------
# FL7707(N) 720x720 vendor init (V5.5 "QV040YNQ" family), adapted to 4 lanes.
# initsel: 0 = variant A (bouffalo_sdk fl7707n_hd395003c30), 1 = variant B
# (iszyzyzzy/ip fl7707n-init.h), 2 = ST7703 RGB30 (old test).
s = open(dst).read()
FL = r'''
static int initsel = 1;
module_param(initsel, int, 0644);
MODULE_PARM_DESC(initsel, "0=FL7707N V5.5 variant A, 1=variant B (default, matches XC040), 2=ST7703 RGB30");

#define FLW(...) mipi_dsi_dcs_write_seq_multi(dsi_ctx, __VA_ARGS__)

static void fl7707_common_head(struct mipi_dsi_multi_context *dsi_ctx, u8 vcom, int variant)
{
	FLW(0xB9, 0xF1, 0x12, 0x87);			/* SETEXTC: FL7707 unlock (ST7703 uses ..83) */
	FLW(0xB2, 0xB4, 0x03, 0x70);			/* 720 lines (0xB4*4) x 720RGB */
	FLW(0xB3, 0x10, 0x10, 0x28, 0x28, 0x03, 0xFF, 0x00, 0x00, 0x00, 0x00);
	FLW(0xB4, 0x80);
	FLW(0xB5, 0x0A, 0x0A);
	if (vcom == 0x8D)
		FLW(0xB6, 0x8D, 0x8D);
	else
		FLW(0xB6, 0x50, 0x50);
	FLW(0xB8, 0x26, 0x22, 0xF0, 0x13);		/* 2-power mode */
	FLW(0xBA, 0x33, 0x81, 0x05, 0xF9, 0x0E, 0x0E, 0x20, 0x00, 0x00, 0x00, 0x00,
	    0x00, 0x00, 0x00, 0x44, 0x25, 0x00, 0x91, 0x0A, 0x00, 0x00, 0x01, 0x4F,
	    0x01, 0x00, 0x00, 0x37);			/* 0x33 = 4 lanes (vendor 2-lane table had 0x31) */
	FLW(0xBC, 0x47);
	FLW(0xBF, 0x02, 0x10, 0x00, 0x80, 0x04);
	FLW(0xC0, 0x73, 0x73, 0x50, 0x50, 0x00, 0x00, 0x12, 0x73, 0x00);
	if (variant == 0)
		FLW(0xC1, 0x36, 0x00, 0x32, 0x32, 0x77, 0xE1, 0x77, 0x77, 0xCC, 0xCC,
		    0xFF, 0xFF, 0x11, 0x11, 0x00, 0x00, 0x32);
	else
		FLW(0xC1, 0x83, 0xC0, 0x32, 0x32, 0x77, 0xF4, 0x77, 0x77, 0xCC, 0xCC,
		    0xFF, 0xFF, 0x11, 0x11, 0x00, 0x00, 0x32);
	FLW(0xC7, 0x10, 0x00, 0x0A, 0x00, 0x00, 0x00, 0x00, 0x00, 0xED, 0xC5, 0x00, 0xA5);
	FLW(0xC8, 0x10, 0x40, 0x1E, 0x03);
	FLW(0xCC, 0x0B);
}

static void fl7707_init_a(struct mipi_dsi_multi_context *dsi_ctx)
{
	fl7707_common_head(dsi_ctx, 0x8D, 0);
	FLW(0xE0, 0x00, 0x0A, 0x0F, 0x2A, 0x33, 0x3F, 0x44, 0x39, 0x06, 0x0C, 0x0E, 0x14,
	    0x15, 0x13, 0x15, 0x10, 0x18, 0x00, 0x0A, 0x0F, 0x2A, 0x33, 0x3F, 0x44, 0x39,
	    0x06, 0x0C, 0x0E, 0x14, 0x15, 0x13, 0x15, 0x10, 0x18);
	FLW(0xE1, 0x11, 0x11, 0x91, 0x00, 0x00, 0x00, 0x00);
	FLW(0xE3, 0x07, 0x07, 0x0B, 0x0B, 0x0B, 0x0B, 0x00, 0x00, 0x00, 0x00, 0xFF, 0x04,
	    0xC0, 0x10);
	FLW(0xE9, 0xC8, 0x10, 0x0A, 0x00, 0x00, 0x80, 0x81, 0x12, 0x31, 0x23, 0x4F, 0x86,
	    0xA0, 0x00, 0x47, 0x08, 0x00, 0x00, 0x0C, 0x00, 0x00, 0x00, 0x00, 0x00, 0x0C,
	    0x00, 0x00, 0x00, 0x98, 0x02, 0x8B, 0xAF, 0x46, 0x02, 0x88, 0x88, 0x88, 0x88,
	    0x88, 0x98, 0x13, 0x8B, 0xAF, 0x57, 0x13, 0x88, 0x88, 0x88, 0x88, 0x88, 0x00,
	    0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00);
	FLW(0xEA, 0x97, 0x0C, 0x09, 0x09, 0x09, 0x78, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	    0x9F, 0x31, 0x8B, 0xA8, 0x31, 0x75, 0x88, 0x88, 0x88, 0x88, 0x88, 0x9F, 0x20,
	    0x8B, 0xA8, 0x20, 0x64, 0x88, 0x88, 0x88, 0x88, 0x88, 0x23, 0x00, 0x00, 0x02,
	    0x71, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
	    0x00, 0x00, 0x00, 0x40, 0x80, 0x81, 0x00, 0x00, 0x00, 0x00);
	FLW(0xEF, 0xFF, 0xFF, 0x01);
}

static void fl7707_init_b(struct mipi_dsi_multi_context *dsi_ctx)
{
	fl7707_common_head(dsi_ctx, 0x50, 1);
	FLW(0xE0, 0x00, 0x0E, 0x1A, 0x29, 0x3A, 0x3F, 0x4C, 0x3E, 0x06, 0x0D, 0x0F, 0x13,
	    0x15, 0x13, 0x14, 0x11, 0x18, 0x00, 0x0E, 0x1A, 0x29, 0x3A, 0x3F, 0x4C, 0x3E,
	    0x06, 0x0D, 0x0F, 0x13, 0x14, 0x13, 0x15, 0x11, 0x18);
	FLW(0xE1, 0x11, 0x11, 0x91, 0x00, 0x00, 0x00, 0x00);
	FLW(0xE3, 0x07, 0x07, 0x0B, 0x0B, 0x0B, 0x0B, 0x00, 0x00, 0x00, 0x00, 0xFF, 0x84,
	    0xC0, 0x10);
	FLW(0xE9, 0xC8, 0x10, 0x0A, 0x10, 0x0E, 0x80, 0x38, 0x12, 0x31, 0x23, 0x4F, 0x86,
	    0x80, 0x38, 0x47, 0x08, 0x18, 0x00, 0x10, 0x00, 0x00, 0x00, 0x18, 0x00, 0x10,
	    0x00, 0x00, 0x00, 0x88, 0xFF, 0x44, 0x46, 0x60, 0x02, 0x28, 0x88, 0x8F, 0xF0,
	    0x28, 0x88, 0xFF, 0x45, 0x57, 0x71, 0x13, 0x38, 0x88, 0x8F, 0xF1, 0x38, 0x00,
	    0x00, 0x00, 0x01, 0x00, 0x80, 0x38, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00);
	FLW(0xEA, 0x96, 0x18, 0x00, 0x00, 0x00, 0xB4, 0x01, 0x0B, 0x41, 0x01, 0x02, 0x00,
	    0xFF, 0x88, 0x03, 0x31, 0x17, 0x75, 0x58, 0x88, 0x8F, 0xF2, 0x08, 0xFF, 0x88,
	    0x02, 0x20, 0x06, 0x64, 0x48, 0x88, 0x8F, 0xF2, 0x08, 0x23, 0x00, 0x00, 0x02,
	    0x9A, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x07,
	    0x8B, 0x00, 0x00, 0x40, 0x80, 0x81, 0x40, 0x80, 0x81, 0x00);
	FLW(0xEF, 0xFF, 0xFF, 0x01);
}

static void rgb30panel_init_sequence(struct mipi_dsi_multi_context *dsi_ctx);

static void itsu_init_sequence(struct mipi_dsi_multi_context *dsi_ctx)
{
	pr_info("panel-itsu: initsel=%d\n", initsel);
	if (initsel == 2) {
		rgb30panel_init_sequence(dsi_ctx);
		return;
	}
	if (initsel == 1)
		fl7707_init_b(dsi_ctx);
	else
		fl7707_init_a(dsi_ctx);
	mipi_dsi_dcs_exit_sleep_mode_multi(dsi_ctx);
	mipi_dsi_msleep(dsi_ctx, 250);		/* vendor: 250 ms after Sleep Out */
}

/* vendor board timing: PCLK 38 MHz, HSA 2 / HBP 44 / HFP 46, VSA 5 / VBP 16 / VFP 50 */
static const struct drm_display_mode itsu_xc040_mode = {
	.hdisplay	= 720,
	.hsync_start	= 720 + 46,
	.hsync_end	= 720 + 46 + 2,
	.htotal		= 720 + 46 + 2 + 44,
	.vdisplay	= 720,
	.vsync_start	= 720 + 50,
	.vsync_end	= 720 + 50 + 5,
	.vtotal		= 720 + 50 + 5 + 16,
	.clock		= 38000,
	.flags		= DRM_MODE_FLAG_NHSYNC | DRM_MODE_FLAG_NVSYNC,
	.width_mm	= 102,
	.height_mm	= 102,
};

static const struct st7703_panel_desc itsu_xc040_desc = {
	.mode = &itsu_xc040_mode,
	.lanes = 4,
	.mode_flags = MIPI_DSI_MODE_VIDEO | MIPI_DSI_MODE_VIDEO_BURST |
		      MIPI_DSI_MODE_NO_EOT_PACKET | MIPI_DSI_MODE_LPM,
	.format = MIPI_DSI_FMT_RGB888,
	.init_sequence = itsu_init_sequence,
};

'''
anchor = "static const struct of_device_id st7703_of_match[] = {"
assert s.count(anchor) == 1
s = s.replace(anchor, FL + anchor)
old = '	{ .compatible = "itsu,xc040-st7703", .data = &rgb30panel_desc },\n'
assert s.count(old) == 1
s = s.replace(old, '	{ .compatible = "itsu,xc040-st7703", .data = &itsu_xc040_desc },\n')
open(dst, "w").write(s)
print("added FL7707 init variants")

# ---------------------------------------------------------------------------
# Runtime-tunable timing / DSI mode for the ITSU desc (applied at probe).
s = open(dst).read()
old = "static const struct drm_display_mode itsu_xc040_mode = {"
assert s.count(old) == 1
s = s.replace(old, r'''static int p_hsa = 2, p_hbp = 44, p_hfp = 46, p_vsa = 5, p_vbp = 16, p_vfp = 50;
static int p_pclk = 38000, p_burst = 2;	/* 2 = non-burst sync events (burst mis-aligns FL7707 lines) */
module_param_named(hsa, p_hsa, int, 0644);
module_param_named(hbp, p_hbp, int, 0644);
module_param_named(hfp, p_hfp, int, 0644);
module_param_named(vsa, p_vsa, int, 0644);
module_param_named(vbp, p_vbp, int, 0644);
module_param_named(vfp, p_vfp, int, 0644);
module_param_named(pclk, p_pclk, int, 0644);
module_param_named(burst, p_burst, int, 0644);

static struct drm_display_mode itsu_xc040_mode = {''')
old = "	.init_sequence = itsu_init_sequence,\n};\n"
assert s.count(old) == 1
s = s.replace(old, old + r'''
static void itsu_apply_params(struct device *dev, struct mipi_dsi_device *dsi)
{
	struct drm_display_mode *m = &itsu_xc040_mode;

	m->hsync_start = 720 + p_hfp;
	m->hsync_end = m->hsync_start + p_hsa;
	m->htotal = m->hsync_end + p_hbp;
	m->vsync_start = 720 + p_vfp;
	m->vsync_end = m->vsync_start + p_vsa;
	m->vtotal = m->vsync_end + p_vbp;
	m->clock = p_pclk;
	dsi->mode_flags = MIPI_DSI_MODE_VIDEO | MIPI_DSI_MODE_NO_EOT_PACKET | MIPI_DSI_MODE_LPM |
			  (p_burst == 1 ? MIPI_DSI_MODE_VIDEO_BURST : p_burst == 0 ? MIPI_DSI_MODE_VIDEO_SYNC_PULSE : 0);
	dev_info(dev, "ITSU timing: pclk=%d hsa=%d hbp=%d hfp=%d vsa=%d vbp=%d vfp=%d %s\n",
		 p_pclk, p_hsa, p_hbp, p_hfp, p_vsa, p_vbp, p_vfp, p_burst == 1 ? "burst" : p_burst == 0 ? "sync-pulse" : "sync-events");
}
''')
old = "	dsi->mode_flags = ctx->desc->mode_flags;\n"
assert s.count(old) == 1
s = s.replace(old, old + "	if (ctx->desc == &itsu_xc040_desc)\n		itsu_apply_params(dev, dsi);\n")
open(dst, "w").write(s)
print("added tunable timing params")

s = open(dst).read()
old = "static int st7703_probe(struct mipi_dsi_device *dsi)\n"
assert s.count(old) == 1
s = s.replace(old, "static const struct st7703_panel_desc itsu_xc040_desc;\n"
                   "static void itsu_apply_params(struct device *dev, struct mipi_dsi_device *dsi);\n\n" + old)
open(dst, "w").write(s)
print("added forward declarations")
