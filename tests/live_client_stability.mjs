// Exercita o cliente real sem navegador ou serviços externos.
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import vm from 'node:vm';

let reloads = 0;
let polls = 0;
const sockets = [];
const status = {dataset: {livePoll: '/s/123456/status/', liveWs: '/ws/participant/00000000-0000-0000-0000-000000000001/', revision: '0'}, textContent: ''};
class FakeSocket {
  static CONNECTING = 0;
  static OPEN = 1;
  constructor(url) {
    this.url = url;
    this.readyState = FakeSocket.CONNECTING;
    sockets.push(this);
    queueMicrotask(() => { this.readyState = FakeSocket.OPEN; this.onopen?.(); });
  }
  send() {}
  close() { this.readyState = 3; this.onclose?.({code: 1000}); }
  event(data) { this.onmessage?.({data: JSON.stringify(data)}); }
}
const document = {
  hidden: false,
  querySelector(selector) { return selector === '[data-live-poll]' ? status : null; },
  querySelectorAll() { return []; },
  addEventListener() {},
};
const context = {
  document, window: {WebSocket: FakeSocket, addEventListener() {}}, navigator: {}, matchMedia: () => ({matches: false}),
  location: {protocol: 'https:', host: 'example.test', pathname: '/s/123456/room/', search: '', reload() { reloads += 1; }},
  WebSocket: FakeSocket, AbortController, URL, JSON, Date, Math, setTimeout, clearTimeout, setInterval, clearInterval,
  fetch: async () => {
    polls += 1;
    return {ok: true, status: 200, redirected: false, headers: {get: () => 'application/json'}, json: async () => ({revision: 0, state: 'lobby'})};
  },
};
vm.runInNewContext(readFileSync(new URL('../static/js/application.js', import.meta.url), 'utf8'), context);
const stableDuration = process.env.MIVOTE_CLIENT_STABILITY_SHORT ? 50 : 61000;
await new Promise(resolve => setTimeout(resolve, stableDuration));
assert.equal(sockets.length, 1, 'conexão saudável não deve abrir sockets extras');
assert.equal(sockets[0].readyState, FakeSocket.OPEN);
assert.equal(reloads, 0, 'conexão ociosa não deve recarregar');
sockets[0].event({type: 'participant.presence_changed'});
sockets[0].event({type: 'participant.joined'});
sockets[0].event({type: 'response.count_changed'});
await new Promise(resolve => setTimeout(resolve, 30));
assert.equal(reloads, 0, 'eventos transitórios não devem recarregar');
const beforeFallback = polls;
sockets[0].close();
await new Promise(resolve => setTimeout(resolve, 50));
assert.ok(polls > beforeFallback, 'queda do socket deve iniciar fallback HTTP');
await new Promise(resolve => setTimeout(resolve, 1600));
assert.equal(sockets.length, 2, 'cliente deve reconectar após queda');
sockets[1].event({type: 'question.opened', revision: 1});
assert.equal(reloads, 1, 'mudança estrutural deve atualizar a página');
console.log(`Cliente estável por ${stableDuration}ms; ${sockets.length} sockets ao final, ${polls} consultas, ${reloads} atualização estrutural.`);
process.exit(0);
