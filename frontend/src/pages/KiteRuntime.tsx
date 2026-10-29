import {installKiteChartTimezone} from '../utils/kiteChartTimezone';
import { Dashboard } from './Dashboard';
import { ViewQueryProvider } from '../components/sim/ViewQueryProvider';
import { useLiveResync } from '../hooks/useLiveResync';
import { LiveFeedBadge } from '../components/live/LiveFeedBadge';
import { BrokerLoginEntry } from '../components/auth/BrokerLoginEntry';
// Trading-only chart setup must not download/create a chart during radio, TV or admin boot.
installKiteChartTimezone();
function Runtime() { useLiveResync(); return <><Dashboard /><LiveFeedBadge /><BrokerLoginEntry /></>; }
export default function KiteRuntime() { return <ViewQueryProvider><Runtime /></ViewQueryProvider>; }
