import {runInNewContext} from 'node:vm';
import {describe, expect, it, vi} from 'vitest';
import {STELLAR_MEDIA_COMMANDS, withStellarMediaCommands} from '../stellarMediaPlugin';

function player(material: string, embedded = true) {
  let keydown: (event: Record<string, unknown>) => void = () => {};
  const postMessage = vi.fn();
  const host = {postMessage};
  const window = embedded ? {} : host;
  runInNewContext(STELLAR_MEDIA_COMMANDS, {
    document:{documentElement:{dataset:{material}}}, window, parent:host,
    addEventListener:(type: string, handler: typeof keydown) => {if(type === 'keydown') keydown = handler;},
  });
  return {postMessage, press:(options: Record<string, unknown> = {}) => {
    const event = {key:'k',ctrlKey:true,metaKey:false,altKey:false,preventDefault:vi.fn(),stopImmediatePropagation:vi.fn(),...options};
    keydown(event);
    return event;
  }};
}

describe('hosted media command shortcut', () => {
  it.each(['stellar','stellar-dark'])('forwards Ctrl+K and Command+K only to the embedding host in %s', material => {
    const frame = player(material);
    const ctrl = frame.press();
    const command = frame.press({ctrlKey:false,metaKey:true,key:'K'});
    expect(frame.postMessage).toHaveBeenCalledTimes(2);
    expect(frame.postMessage).toHaveBeenLastCalledWith({type:'sterling.media.command-palette'},'*');
    expect(ctrl.preventDefault).toHaveBeenCalledOnce();
    expect(command.stopImmediatePropagation).toHaveBeenCalledOnce();
  });

  it.each(['','default','europe','stellar-untrusted'])('retains native player shortcuts for material %s', material => {
    const frame = player(material), event = frame.press();
    expect(frame.postMessage).not.toHaveBeenCalled();
    expect(event.preventDefault).not.toHaveBeenCalled();
  });

  it('retains unmodified K playback, other shortcuts and Alt combinations', () => {
    const frame = player('stellar');
    for (const options of [{ctrlKey:false},{key:'m'},{altKey:true}]) {
      expect(frame.press(options).preventDefault).not.toHaveBeenCalled();
    }
    expect(frame.postMessage).not.toHaveBeenCalled();
  });

  it('does not forward shortcuts from a standalone player', () => {
    const frame = player('stellar', false), event = frame.press();
    expect(frame.postMessage).not.toHaveBeenCalled();
    expect(event.preventDefault).not.toHaveBeenCalled();
  });

  it('preserves the complete player asset and installs one host extension', () => {
    const source = '/* existing player material bridge */\n(()=>{})();\n';
    const hosted = withStellarMediaCommands(source);
    expect(hosted.startsWith(source)).toBe(true);
    expect(withStellarMediaCommands(hosted)).toBe(hosted);
    expect(source).not.toContain('command-palette');
  });
});
