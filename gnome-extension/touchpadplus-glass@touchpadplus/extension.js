// TouchPad+ Glass: live backdrop blur behind the TouchPad+ settings window only.
//
// GNOME gives apps no way to ask for blur-behind, so the Shell does it: a plain actor is placed
// beneath the window's surface and blurs whatever has already been painted behind it.
// The blur strength is read from ~/.config/touchpadplus/gui.toml ("blur = <px>") and follows live edits.
import Clutter from 'gi://Clutter';
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import Meta from 'gi://Meta';
import Shell from 'gi://Shell';
import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';

const APP_ID = 'io.github.touchpadplus';
const EFFECT = 'touchpadplus-glass';
const DEFAULT_BLUR = 24;   // px
const MAX_BLUR = 60;
const BRIGHTNESS = 0.95;

export default class TouchpadPlusGlass extends Extension {
    enable() {
        this._tracked = new Map(); // Meta.Window -> {blur, effect, ids}
        this._configFile = Gio.File.new_for_path(
            GLib.build_filenamev([GLib.get_home_dir(), '.config', 'touchpadplus', 'gui.toml']));
        this._loadConfig();
        this._monitor = this._configFile.monitor_file(Gio.FileMonitorFlags.NONE, null);
        this._monitorId = this._monitor.connect('changed', () => this._scheduleReload());

        this._mapId = global.window_manager.connect('map', (_wm, actor) => this._consider(actor.meta_window));
        for (const actor of global.get_window_actors())
            this._consider(actor.meta_window);
    }

    disable() {
        global.window_manager.disconnect(this._mapId);
        this._mapId = 0;
        if (this._reloadId)
            GLib.source_remove(this._reloadId);
        this._reloadId = 0;
        this._monitor.disconnect(this._monitorId);
        this._monitor.cancel();
        this._monitor = null;
        for (const win of [...this._tracked.keys()])
            this._release(win);
        this._tracked = null;
        this._configFile = null;
    }

    // ---- configuration -------------------------------------------------------------------------
    _loadConfig() {
        let blur = DEFAULT_BLUR;
        try {
            const [ok, bytes] = this._configFile.load_contents(null);
            const match = ok && /^\s*blur\s*=\s*(\d+)/m.exec(new TextDecoder().decode(bytes));
            if (match)
                blur = Math.min(MAX_BLUR, Math.max(0, parseInt(match[1], 10)));
        } catch (_e) {
            // no file yet: use the default
        }
        this._blurRadius = blur;
    }

    _scheduleReload() {
        if (this._reloadId)
            GLib.source_remove(this._reloadId);
        this._reloadId = GLib.timeout_add(GLib.PRIORITY_DEFAULT, 120, () => {
            this._reloadId = 0;
            this._loadConfig();
            for (const entry of this._tracked.values())
                this._applyStrength(entry.effect);
            return GLib.SOURCE_REMOVE;
        });
    }

    _applyStrength(effect) {
        effect.enabled = this._blurRadius > 0;
        if (this._blurRadius <= 0)
            return;
        // Older Shells call the strength "radius", newer ones "sigma" (half the radius).
        if ('sigma' in effect)
            effect.sigma = Math.max(1, Math.round(this._blurRadius / 2));
        else
            effect.radius = this._blurRadius;
    }

    // ---- windows -------------------------------------------------------------------------------
    _isOurs(win) {
        return win.get_window_type() === Meta.WindowType.NORMAL &&
            (win.get_wm_class() === APP_ID || win.get_gtk_application_id() === APP_ID);
    }

    _consider(win) {
        if (!win || this._tracked.has(win) || !this._isOurs(win))
            return;
        const actor = win.get_compositor_private();
        if (!actor)
            return;

        // Sits below the window surface; covers only the visible frame (not the client-side shadow margin).
        const blur = new Clutter.Actor({name: EFFECT});
        const effect = new Shell.BlurEffect({
            mode: Shell.BlurMode.BACKGROUND,
            brightness: BRIGHTNESS,
        });
        this._applyStrength(effect);
        blur.add_effect_with_name(EFFECT, effect);
        actor.insert_child_at_index(blur, 0);

        const sync = () => {
            const frame = win.get_frame_rect();
            const buffer = win.get_buffer_rect();
            blur.set_position(frame.x - buffer.x, frame.y - buffer.y);
            blur.set_size(frame.width, frame.height);
        };
        const ids = [
            win.connect('size-changed', sync),
            win.connect('position-changed', sync),
            win.connect('unmanaged', () => this._release(win)),
        ];
        this._tracked.set(win, {blur, effect, ids});
        sync();
    }

    _release(win) {
        const entry = this._tracked?.get(win);
        if (!entry)
            return;
        this._tracked.delete(win);
        for (const id of entry.ids)
            win.disconnect(id);
        entry.blur.remove_effect_by_name(EFFECT);
        entry.blur.destroy();
    }
}
