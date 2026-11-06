/** Existing globals in the real player documents; accessed only in frame.evaluate. */
type RadioFixtureStation = {id: string; title: string};
type RadioFixtureSnapshot = {stations: RadioFixtureStation[]; loading: boolean};
interface RadioFixtureCatalogue {
  snapshot(): RadioFixtureSnapshot;
  load(): Promise<void>;
  pause(): void;
}
declare var MASTER_POOL: RadioFixtureStation[];
declare var radioCatalog: RadioFixtureCatalogue;
declare var radioDirectorySnapshot: RadioFixtureSnapshot;
declare var sourceSyncController: AbortController | null;
declare var isSyncingSources: boolean;
declare var sourceChannelCache: Record<string, unknown>;
declare var iptvSources: Array<{id: string; name: string; url: string; selected: boolean}>;
declare var playlistFilterMode: string;
declare function syncAllActivePlaylists(force: boolean): Promise<void>;
declare var allChannels: Array<{name: string}>;
