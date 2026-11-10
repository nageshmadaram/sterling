declare module 'qrcode' { export function toDataURL(text:string, options?:{width?:number;margin?:number,errorCorrectionLevel?:'M'|'L'|'Q'|'H'}):Promise<string>; }
