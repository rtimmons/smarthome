class ActiveCells {
    onMessage(e) {
        // TODO: move to onMessage for each cell
        e.Globals.App.eachCell(cell => {
            if (!cell.config || !cell.config.activeWhenRoom) {
                return;
            }
            cell.setActive(cell.isActiveForRoom(e.Event.ToRoom));
        });
    }
}

class FetchStateOnRoomChange {
    onMessage(e) {
        // TODO: move to App
        e.Globals.App.fetchState();
    }
}

class FetchThermostatStateOnRoomChange {
    onMessage(e) {
        e.Globals.App.fetchThermostatState();
    }
}

class ThermostatUpdater {
    onMessage(e) {
        e.Globals.App.setThermostatState(
            e.Event.Room,
            e.Event.Thermostat
        );
    }
}

class RoomSaver {
    onMessage(e) {
        if (e.Topic == 'App.Initialized') {
            var room = window.cookies.get('Room') || 'Kitchen';
            var aliases = (e.Globals.App.baseConfig || {}).roomAliases || {};
            if (Object.prototype.hasOwnProperty.call(aliases, room)) {
                room = aliases[room];
            }
            e.Globals.App.changeRoom(room);
        }

        if (e.Topic != 'Room.Changed') {
            return;
        }

        window.cookies.set('Room', e.Event.ToRoom);
    }
}

function normalizeBannerValue(value) {
    if (typeof value !== 'string') {
        return '';
    }
    return value.trim();
}

function parseSiriusMetadataSegment(segment) {
    var normalized = normalizeBannerValue(segment);
    if (!normalized) {
        return null;
    }

    var equalsMatch = normalized.match(/^([A-Z]+)=(.*)$/);
    if (equalsMatch) {
        return {
            key: equalsMatch[1],
            value: normalizeBannerValue(equalsMatch[2]),
        };
    }

    var spacedMatch = normalized.match(/^([A-Z]+)\s+(.+)$/);
    if (spacedMatch) {
        return {
            key: spacedMatch[1],
            value: normalizeBannerValue(spacedMatch[2]),
        };
    }

    return null;
}

function parseSiriusMetadata(value) {
    var normalized = normalizeBannerValue(value);
    if (!normalized || normalized.indexOf('|') < 0) {
        return null;
    }

    var metadata = {};
    normalized.split('|').forEach(segment => {
        var parsed = parseSiriusMetadataSegment(segment);
        if (!parsed || !parsed.key || !parsed.value) {
            return;
        }
        metadata[parsed.key] = parsed.value;
    });

    if (!metadata.TITLE && !metadata.ARTIST) {
        return null;
    }

    return metadata;
}

function parseTrackMetadata(track) {
    if (!track) {
        return {};
    }

    var titleMetadata = parseSiriusMetadata(track.title);
    var artistMetadata = parseSiriusMetadata(track.artist);
    var albumMetadata = parseSiriusMetadata(track.album);
    return Object.assign({}, albumMetadata, artistMetadata, titleMetadata);
}

function formatBannerText(track) {
    if (!track) {
        return '';
    }

    var siriusMetadata = parseTrackMetadata(track);
    var title = normalizeBannerValue(siriusMetadata.TITLE || track.title);
    var artist = normalizeBannerValue(
        siriusMetadata.ARTIST || track.artist || track.stationName
    );

    if (siriusMetadata.TITLE) {
        return [title, artist].filter(Boolean).join(' - ');
    }

    return [title, artist].filter(Boolean).join(' — ');
}

function freshnessFromMeta(meta) {
    if (meta && meta.unknown) {
        return 'unknown';
    }
    if (meta && meta.stale) {
        return 'stale';
    }
    return 'live';
}

function acceptsRequestSequence(listener, event) {
    var sequence = event && event.RequestSequence;
    if (typeof sequence !== 'number') {
        return true;
    }
    if (
        typeof listener.latestRequestSequence === 'number' &&
        sequence < listener.latestRequestSequence
    ) {
        return false;
    }
    listener.latestRequestSequence = sequence;
    return true;
}

function displayedIntent(status) {
    if (!status) {
        return null;
    }

    return status.activeIntent || status.recentIntent || null;
}

function zoneMembersForRoom(zones, roomName) {
    if (!Array.isArray(zones) || !roomName) {
        return null;
    }

    var zone = zones.find(candidate =>
        Array.isArray(candidate.members) &&
        candidate.members.indexOf(roomName) >= 0
    );
    return zone ? zone.members : null;
}

function reconcileGroupAllIntent(intent, zones) {
    if (
        !intent ||
        !intent.targetRoom ||
        !Array.isArray(intent.roomNames)
    ) {
        return intent;
    }

    var members = zoneMembersForRoom(zones, intent.targetRoom);
    if (!members) {
        return intent;
    }

    var joinedRooms = intent.roomNames.filter(
        roomName => members.indexOf(roomName) >= 0
    );
    var missingRooms = intent.roomNames.filter(
        roomName => joinedRooms.indexOf(roomName) < 0
    );
    var observedComplete = missingRooms.length === 0;
    var message = intent.message;

    if (observedComplete) {
        message =
            'Joined all to ' +
            intent.targetRoom +
            ' (' +
            joinedRooms.length +
            '/' +
            intent.roomNames.length +
            ')';
    } else if (intent.status === 'running') {
        message =
            'Joining all to ' +
            intent.targetRoom +
            ' (' +
            joinedRooms.length +
            '/' +
            intent.roomNames.length +
            ')';
    }

    return Object.assign({}, intent, {
        joinedRooms: joinedRooms,
        missingRooms: missingRooms,
        observedComplete: observedComplete,
        message: message,
    });
}

function reconcileIntentStatus(status, zones) {
    if (!status || !Array.isArray(zones)) {
        return status || {};
    }

    return Object.assign({}, status, {
        activeIntent: reconcileGroupAllIntent(status.activeIntent, zones),
        recentIntent: reconcileGroupAllIntent(status.recentIntent, zones),
    });
}

function zoneMutationSatisfied(mutation, zones) {
    if (!mutation || !Array.isArray(zones)) {
        return false;
    }

    var anchorMembers = zoneMembersForRoom(zones, mutation.anchorRoom);
    var roomMembers = zoneMembersForRoom(zones, mutation.room);
    if (!anchorMembers || !roomMembers) {
        return false;
    }

    if (mutation.desiredJoined) {
        return anchorMembers.indexOf(mutation.room) >= 0;
    }

    if (mutation.room === mutation.anchorRoom) {
        return roomMembers.length === 1;
    }

    return anchorMembers.indexOf(mutation.room) < 0;
}

function intentBannerText(status) {
    var intent = displayedIntent(status);
    if (!intent || !intent.message) {
        return '';
    }

    return intent.message;
}

function intentHasError(status) {
    var intent = displayedIntent(status);
    if (!intent) {
        return false;
    }

    return (
        !intent.observedComplete &&
        (intent.status === 'failed' ||
            intent.status === 'timed_out')
    );
}

class BackgroundChanger {
    constructor() {
        this.latestRequestSequence = 0;
    }

    onMessage(e) {
        if (!acceptsRequestSequence(this, e.Event)) {
            return;
        }
        var state = (e.Event && e.Event.State) || {};
        var meta = (e.Event && e.Event.Meta) || {};
        var freshness = freshnessFromMeta(meta);
        var track = state.currentTrack;
        if (typeof e.Globals.App.setSonosMediaFreshness === 'function') {
            e.Globals.App.setSonosMediaFreshness(freshness, meta);
        } else {
            e.Globals.App.setSonosStateStale(freshness === 'stale');
        }
        if (freshness === 'unknown') {
            e.Globals.App.setBackgroundImage('');
            e.Globals.App.setTrackBanner('');
            return;
        }
        if (!track) {
            e.Globals.App.setBackgroundImage('');
            e.Globals.App.setTrackBanner('');
            return;
        }

        // Artwork can contain text and bright detail. Controls always keep a
        // solid background, including when media state is stale or changes.
        e.Globals.App.setBackgroundImage('');

        var bannerText = formatBannerText(track);
        if (freshness === 'stale' && meta.ageMs > 0) {
            bannerText = [bannerText, '(stale ' + Math.round(meta.ageMs / 1000) + 's)']
                .filter(Boolean)
                .join(' ');
        }
        e.Globals.App.setTrackBanner(bannerText);
    }
}

class ZoneUpdater {
    constructor() {
        this.latestRequestSequence = 0;
    }

    // TODO: move to MusicController
    simplify(zones) {
        if (!Array.isArray(zones)) {
            return [];
        }
        return zones.map(zone => {
            return {
                members: (zone.members || []).map(m => m.roomName),
            };
        });
    }

    onMessage(e) {
        if (!acceptsRequestSequence(this, e.Event)) {
            return;
        }
        var meta = (e.Event && e.Event.Meta) || {};
        var freshness = freshnessFromMeta(meta);
        if (freshness === 'unknown') {
            e.Globals.App.setZonesUnknown(true);
            return;
        }
        if (freshness === 'stale') {
            e.Globals.App.setZonesStale(meta, this.simplify(e.Event.Zones));
            return;
        }

        var zones = this.simplify(e.Event.Zones);
        e.Globals.App.updateZones(zones, meta);
    }
}

class GenericOnPress {
    // TODO: move to Cell
    onMessage(e) {
        var onPress = e.Event.Cell.config.onPress;
        if (!onPress) {
            return;
        }

        var action = onPress.action;
        var args = onPress.args;
        e.Globals.App.onAction(action, args, e);
    }
}

class GenericOnDoublePress {
    // TODO: move to Cell
    onMessage(e) {
        var onPress = e.Event.Cell.config.onDoublePress;
        if (!onPress) {
            return;
        }

        var action = onPress.action;
        var args = onPress.args;
        e.Globals.App.onAction(action, args, e);
    }
}

class IntentUpdater {
    constructor() {
        this.latestRequestSequence = 0;
    }

    onMessage(e) {
        if (!acceptsRequestSequence(this, e.Event)) {
            return;
        }
        var status = e.Event.Status || {};
        e.Globals.App.updateIntentStatus(status);
    }
}

if (typeof module !== 'undefined' && module.exports) {
    module.exports = {
        ActiveCells: ActiveCells,
        RoomSaver: RoomSaver,
        BackgroundChanger: BackgroundChanger,
        FetchThermostatStateOnRoomChange: FetchThermostatStateOnRoomChange,
        displayedIntent: displayedIntent,
        freshnessFromMeta: freshnessFromMeta,
        formatBannerText: formatBannerText,
        intentBannerText: intentBannerText,
        intentHasError: intentHasError,
        parseSiriusMetadata: parseSiriusMetadata,
        reconcileIntentStatus: reconcileIntentStatus,
        IntentUpdater: IntentUpdater,
        ZoneUpdater: ZoneUpdater,
        ThermostatUpdater: ThermostatUpdater,
        zoneMutationSatisfied: zoneMutationSatisfied,
    };
}
