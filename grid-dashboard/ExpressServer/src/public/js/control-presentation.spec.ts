import {expect} from 'chai';

const {resolve} = require('./control-presentation');
const {config} = require('./config');
const present = (action: string, args: unknown[] = [], state = {}, emoji = 'SingleUp') =>
    resolve({emoji, onPress: {action, args}}, state, config);

describe('Control pictograms match dispatched actions', () => {
    it('distinguishes a covering movement from volume despite the same legacy arrow', () => {
        expect(present('Blinds.Move', ['Roller', 'Up']).key).to.equal('RollerUp');
        expect(present('Blinds.Move', ['Blackout', 'Down']).key).to.equal('BlackoutDown');
        expect(present('Music.VolumeUp').key).to.equal('VolumeUp');
    });

    it('shows the next grouping action and never implies mute', () => {
        expect(present('Music.ToggleRoom', ['Kitchen'], {active: false}).key).to.equal('GroupJoin');
        expect(present('Music.ToggleRoom', ['Kitchen'], {active: true}).key).to.equal('GroupLeave');
        const unknown = present('Music.ToggleRoom', ['Kitchen'], {unknown: true});
        expect(unknown.key).to.equal('?');
        expect(unknown.label).to.equal('Grouping unavailable for Kitchen');
        expect(present('Music.ToggleRoom', ['Kitchen'], {stale: true}).key).to.equal('?');
    });

    it('represents the playback toggle, TV audio, printing, and reload literally', () => {
        expect(present('Music.PlayPause', [], {}, 'Play').key).to.equal('PlayPause');
        expect(present('Music.Preset', ['$room-tv'], {}, 'Film').key).to.equal('TVAudio');
        expect(present('Printer.Preset', ['fixture-preset'], {}, 'Calendar').key).to.equal('PrintLabel');
        expect(present('App.Refresh', [], {}, 'Notes').key).to.equal('Refresh');
    });

    it('identifies favorites as playback sources even for an unknown mnemonic', () => {
        const favorite = present('Music.Favorite', ['Synthetic Favorite'], {}, 'Dog');
        expect(favorite.key).to.equal('MusicFavorite');
        expect(favorite.label).to.equal('Play Synthetic Favorite');
    });
});
