import {mergeConfig} from 'vite';
import config from './vite.config';
import {stellarMediaCommands} from './stellarMediaPlugin';

// Preserve the canonical API, identity, history and private-document plugins.
export default mergeConfig(config, {plugins:[stellarMediaCommands()]});
