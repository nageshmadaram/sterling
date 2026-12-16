export type ServerSentEvent = {
  type: string;
  data: string;
  id: string;
};

const EVENT_SEPARATOR = /\r\n\r\n|\n\n|\r\r/;
const MAX_BUFFER_LENGTH = 1_000_000;

export class ServerSentEventParser {
  private buffer = '';
  private lastEventId = '';

  push(chunk: string): ServerSentEvent[] {
    this.buffer += chunk;
    if (this.buffer.length > MAX_BUFFER_LENGTH && !EVENT_SEPARATOR.test(this.buffer)) {
      throw new Error('Server event exceeded the maximum frame size');
    }

    const events: ServerSentEvent[] = [];
    let separator: RegExpExecArray | null;
    while ((separator = EVENT_SEPARATOR.exec(this.buffer))) {
      const block = this.buffer.slice(0, separator.index);
      this.buffer = this.buffer.slice(separator.index + separator[0].length);
      const event = this.parseBlock(block);
      if (event) events.push(event);
    }
    return events;
  }

  private parseBlock(block: string): ServerSentEvent | null {
    let type = '';
    const data: string[] = [];
    for (const line of block.split(/\r\n|\r|\n/)) {
      if (!line || line.startsWith(':')) continue;
      const colon = line.indexOf(':');
      const field = colon < 0 ? line : line.slice(0, colon);
      let value = colon < 0 ? '' : line.slice(colon + 1);
      if (value.startsWith(' ')) value = value.slice(1);
      if (field === 'event') type = value;
      else if (field === 'data') data.push(value);
      else if (field === 'id' && !value.includes('\0')) this.lastEventId = value;
    }
    return data.length ? { type: type || 'message', data: data.join('\n'), id: this.lastEventId } : null;
  }
}
