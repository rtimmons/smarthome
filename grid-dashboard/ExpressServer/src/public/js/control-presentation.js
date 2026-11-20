(function(root, factory) {
    if (typeof module === 'object' && module.exports) {
        module.exports = factory();
    } else {
        root.ControlPresentation = factory();
    }
})(this, function() {
    // Resolve from the dispatched action and arguments. Legacy emoji names are
    // only room identifiers or load-failure fallbacks, never action semantics.
    function resolve(cell, state, config) {
        var press = cell.onPress || {};
        var args = press.args || [];
        var result = { key: cell.emoji, group: 'none', label: '', fallback: cell.emoji };
        var room = cell.togglesRoom || args[0] || '';
        switch (press.action) {
            case 'ChangeRoom':
                result.group = 'room';
                result.label = 'Select ' + room;
                if (cell.onDoublePress && cell.onDoublePress.action === 'AllJoin') {
                    result.doubleLabel = 'Group all speakers with ' + cell.onDoublePress.args[0];
                }
                break;
            case 'Music.ToggleRoom':
                result.group = 'group';
                result.key = state.unknown || state.stale ? '?' : state.active ? 'GroupLeave' : 'GroupJoin';
                result.fallback = result.key;
                result.label = state.unknown || state.stale
                    ? 'Grouping unavailable for ' + room
                    : (state.active ? 'Remove ' + room + ' from' : 'Add ' + room + ' to') + ' this speaker group';
                break;
            case 'Blinds.Move':
                result.group = 'blinds';
                result.key = (args[0] === 'Blackout' ? 'Blackout' : 'Roller') + args[1];
                result.label = (args[1] === 'Up' ? 'Raise ' : 'Lower ') + (args[0] === 'Blackout' ? 'blackout blind' : 'roller blind');
                break;
            case 'Lights.Scene':
                result.group = 'lights';
                result.key = { High: 'BrightLights', Medium: 'MediumLights', Off: 'LightsOff' }[args[1]];
                result.label = { High: 'Bright lights', Medium: 'Medium lights', Off: 'Lights off' }[args[1]];
                if (cell.onDoublePress) result.doubleLabel = 'All lights off';
                break;
            case 'Music.VolumeUp':
                result.group = 'volume'; result.key = 'VolumeUp'; result.label = 'Raise group volume';
                break;
            case 'Music.VolumeDown':
                result.group = 'volume'; result.key = 'VolumeDown'; result.label = 'Lower group volume';
                if (cell.onDoublePress && cell.onDoublePress.action === 'Music.SetVolume') {
                    result.doubleLabel = 'Set group volume to ' + cell.onDoublePress.args[0];
                }
                break;
            case 'Music.VolumeSame':
                result.group = 'volume'; result.key = 'VolumeMatch'; result.label = 'Match speaker volumes';
                break;
            case 'Music.Favorite':
                result.group = 'favorite';
                result.key = (config.favoriteIcons || {})[args[0]] || 'MusicFavorite';
                result.label = 'Play ' + args[0];
                break;
            case 'Music.Preset':
                result.group = 'tv'; result.key = 'TVAudio'; result.label = 'Apply TV audio and its saved speaker grouping';
                break;
            case 'Music.PlayPause':
                result.group = 'transport'; result.key = 'PlayPause'; result.label = 'Toggle play or pause';
                break;
            case 'Music.Pause':
                result.group = 'transport'; result.key = 'Pause'; result.label = 'Pause playback';
                break;
            case 'Music.Next':
                result.group = 'transport'; result.key = 'Next'; result.label = 'Next track';
                break;
            case 'LedGrid.Start':
                result.group = 'animation';
                result.key = {rainbow: 'Rainbow', sparkle: 'Sparkles', tetris: 'Tetris'}[args[0]];
                result.label = 'Start ' + args[0] + ' wall animation';
                break;
            case 'Printer.Preset':
                result.group = 'print'; result.key = 'PrintLabel';
                result.label = (config.printerPresetLabels || {})[args[0]] || 'Print saved label preset';
                break;
            case 'App.Refresh':
                result.group = 'refresh'; result.key = 'Refresh'; result.label = 'Reload dashboard';
                break;
            case 'Music.FetchState':
                result.group = 'status'; result.label = 'Refresh playback status';
                break;
        }
        return result;
    }
    return { resolve: resolve };
});
