import {ColorType, type IChartApi} from 'lightweight-charts';

/** Presentation-only chart roles; series, studies and direction are excluded. */
export type ChartChrome = {
  bg: string;
  surface: string;
  surfaceHover?: string;
  border: string;
  text: string;
  dim: string;
  fontFamily?: string;
  fontSize?: number;
  grid?: string;
};

/** Repaint the existing canvas without disposing data, viewport or listeners. */
export function applyChartChrome(chart: IChartApi, chrome: ChartChrome) {
  chart.applyOptions({
    layout: {
      background: {type: ColorType.Solid, color: chrome.bg},
      textColor: chrome.dim,
      ...(chrome.fontFamily ? {fontFamily: chrome.fontFamily} : {}),
      ...(chrome.fontSize ? {fontSize:chrome.fontSize} : {}),
    },
    grid: {
      vertLines: {color: chrome.grid || chrome.border + '66'},
      horzLines: {color: chrome.grid || chrome.border + '66'},
    },
    crosshair: {
      vertLine: {labelBackgroundColor: chrome.surface},
      horzLine: {labelBackgroundColor: chrome.surface},
    },
  });
}
