export class FakeWebSocket extends EventTarget {
  static instances: FakeWebSocket[] = [];

  readonly url: string;
  readonly sent: string[] = [];
  closedWith: number | undefined;

  constructor(url: string) {
    super();
    this.url = url;
    FakeWebSocket.instances.push(this);
  }

  static latest(): FakeWebSocket {
    const socket = FakeWebSocket.instances.at(-1);

    if (socket === undefined) {
      throw new Error('No WebSocket was opened.');
    }

    return socket;
  }

  static reset(): void {
    FakeWebSocket.instances = [];
  }

  send(data: string): void {
    this.sent.push(data);
  }

  close(code?: number): void {
    this.closedWith = code;
  }

  serverOpen(): void {
    this.dispatchEvent(new Event('open'));
  }

  serverMessage(data: unknown): void {
    this.dispatchEvent(new MessageEvent('message', { data }));
  }

  serverClose(code: number): void {
    this.dispatchEvent(new CloseEvent('close', { code }));
  }
}
