import type { ClaySceneDef } from '../types';
import { kiteCandles } from './kite/candles';
import { kiteMoney } from './kite/money';
import { kiteDashboard } from './kite/dashboard';
import { kitePixel } from './kite/pixel';
import { kiteGlassBars } from './kite/glass-bars';
import { kiteCash } from './kite/cash';
import { kiteSafe } from './kite/safe';
import { kitePyramid } from './kite/pyramid';
import { kitePieArrow } from './kite/pie-arrow';
import { kiteAnalyticsApp } from './kite/analytics-app';
import { radioPlayer } from './radio/player';
import { radioWave } from './radio/wave';
import { radioNotes } from './radio/notes';
import { radioSpeaker } from './radio/speaker';
import { radioHeadphones } from './radio/headphones';
import { radioGlassNote } from './radio/glass-note';
import { radioGuitarist } from './radio/guitarist';
import { radioStudio } from './radio/studio';
import { radioMegaphone } from './radio/megaphone';
import { radioRobot } from './radio/robot';
import { tvRocket } from './tv/rocket';
import { tvUfo } from './tv/ufo';
import { tvConsole } from './tv/console';
import { tvJoystick } from './tv/joystick';
import { tvSatellite } from './tv/satellite';
import { tvSatelliteDish } from './tv/satellite-dish';
import { tvArcade } from './tv/arcade';
import { tvPopcorn } from './tv/popcorn';
import { tvCinemaSnacks } from './tv/cinema-snacks';
import { tvTicket } from './tv/ticket';
import { tvCouch } from './tv/couch';

/** Every Sterling Clay scene. Ids are stable: saved loader preferences refer to them. */
export const CLAY_SCENES: readonly ClaySceneDef[] = [
  kiteCandles,
  kiteMoney,
  kiteDashboard,
  kitePixel,
  kiteGlassBars,
  kiteCash,
  kiteSafe,
  kitePyramid,
  kitePieArrow,
  kiteAnalyticsApp,
  radioPlayer,
  radioWave,
  radioNotes,
  radioSpeaker,
  radioHeadphones,
  radioGlassNote,
  radioGuitarist,
  radioStudio,
  radioMegaphone,
  radioRobot,
  tvRocket,
  tvUfo,
  tvConsole,
  tvJoystick,
  tvSatellite,
  tvSatelliteDish,
  tvArcade,
  tvPopcorn,
  tvCinemaSnacks,
  tvTicket,
  tvCouch,
];

export const clayScene = (id: string) => CLAY_SCENES.find(scene => scene.id === id);
