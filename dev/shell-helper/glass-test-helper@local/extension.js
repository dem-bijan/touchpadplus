import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import Meta from 'gi://Meta';
import Shell from 'gi://Shell';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';

Gio._promisify(Shell.Screenshot.prototype, 'screenshot', 'screenshot_finish');
const UUID = 'touchpadplus-glass@touchpadplus';

export default class Helper extends Extension {
    enable() {
        const cmdFile = GLib.getenv('GLASS_TRIGGER');
        this._busy = false;
        this._id = GLib.timeout_add(GLib.PRIORITY_DEFAULT, 250, () => {
            if (!this._busy && GLib.file_test(cmdFile, GLib.FileTest.EXISTS)) {
                const [, bytes] = GLib.file_get_contents(cmdFile);
                GLib.unlink(cmdFile);
                this._busy = true;
                this._run(new TextDecoder().decode(bytes).trim()).finally(() => { this._busy = false; });
            }
            return GLib.SOURCE_CONTINUE;
        });
    }
    disable() { if (this._id) GLib.source_remove(this._id); this._id = 0; }

    _win() {
        return global.get_window_actors().map(a => a.meta_window)
            .find(w => w.get_wm_class() === 'io.github.touchpadplus');
    }

    async _run(line) {
        const [cmd, ...args] = line.split(/\s+/);
        try {
            if (cmd === 'shot') {
                const stream = Gio.File.new_for_path(args[0]).replace(null, false, Gio.FileCreateFlags.NONE, null);
                try { await new Shell.Screenshot().screenshot(false, stream); } finally { stream.close(null); }
            } else if (cmd === 'maximize') this._win().maximize(Meta.MaximizeFlags.BOTH);
            else if (cmd === 'unmaximize') this._win().unmaximize(Meta.MaximizeFlags.BOTH);
            else if (cmd === 'resize') { const [w, h] = args[0].split('x').map(Number); const f = this._win().get_frame_rect(); this._win().move_resize_frame(false, f.x, f.y, w, h); }
            else if (cmd === 'hideoverview') Main.overview.hide();
            else if (cmd === 'disable') Main.extensionManager.disableExtension(UUID);
            else if (cmd === 'enable') Main.extensionManager.enableExtension(UUID);
            else if (cmd === 'info') { const f = this._win().get_frame_rect(), b = this._win().get_buffer_rect(); log(`HELPER info frame=${f.x},${f.y} ${f.width}x${f.height} buffer=${b.x},${b.y} ${b.width}x${b.height}`); }
        } catch (e) { log(`HELPER ${cmd} failed: ${e}`); }
    }
}
