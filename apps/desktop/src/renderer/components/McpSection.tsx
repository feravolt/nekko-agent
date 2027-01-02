import React, { useEffect, useState } from 'react';
import type { AppSettings, McpServerStatus } from '@nekko-agent/shared';
import { useStore } from '../store.js';
import { tx } from '../texts.js';
import { takeMcpTarget } from '../openMcpApps.js';
import { SettingRow, SettingsLabel, SettingsSection } from './SettingsSection.js';
import { StatusDot } from './primitives/index.js';
import { usePluginConnectors } from './pluginConnectors.js';
import { HYPERGATE_ENTRY_ID, mcpServerWhere } from './HypergateConnector.js';

export function McpSection({
  settings, update,
}: {
  settings: AppSettings;
  update: (patch: Partial<AppSettings>) => void;
}) {
  const pushToast = useStore((s) => s.pushToast);
  const [editing, setEditing] = useState<string>();
  const [removing, setRemoving] = useState<string>();
  useEffect(() => {
    if (takeMcpTarget()) {
      const target = document.getElementById('apps-mcp-servers');
      target?.scrollIntoView?.({ block: 'start' });
      target?.querySelector<HTMLButtonElement>('[data-add-local]')?.focus({ preventScroll: true });
    }
  }, []);
  const servers = settings.mcpServers ?? [];
  const fromPlugins = usePluginConnectors();
  const [status, setStatus] = useState<McpServerStatus[]>([]);
  const [busy, setBusy] = useState(false);
  const setServers = (next: typeof servers) => update({ mcpServers: next });
  const add = (url: boolean) => {
    // LAN HTTP does not expose randomUUID. getRandomValues also works on those origins.
    // The provider sees mcp__<id>__<tool>. Leave 39 characters for tool names.
    const id = 'm_' + Array.from(crypto.getRandomValues(new Uint8Array(8)), (n) => n.toString(16).padStart(2, '0')).join('');
    setEditing(id);
    setServers([...servers, { id, enabled: false, ...(url
      ? { name: 'http server', command: '', args: [], url: 'http://localhost:7777/mcp' }
      : { name: 'filesystem', command: 'npx', args: ['-y', '@modelcontextprotocol/server-filesystem', '.'] }) }]);
  };
  const edit = (id: string, patch: Partial<(typeof servers)[number]>) =>
    setServers(servers.map((s) => (s.id === id ? { ...s, ...patch } : s)));
  const remove = (id: string) => setServers(servers.filter((s) => s.id !== id));
  const connect = async () => {
    setBusy(true);
    try {
      const st = await window.nekko.getMcpStatus();
      setStatus(st);
      const tools = st.reduce((n, s) => n + s.tools.length, 0);
      pushToast('success', `Connected ${st.filter((s) => s.connected).length}/${st.length} server(s), ${tools} tool(s).`);
    } catch (e) {
      pushToast('error', (e as Error).message);
    }
    setBusy(false);
  };
  const stOf = (id: string) => status.find((s) => s.id === id);

  return (
    <SettingsSection
      id="apps-mcp-servers"
      title={tx('MCP servers')}
      help="Extra tools for the agent. Enabled servers' tools are offered in every chat."
      actions={<>
        <button className="btn btn-ghost py-1 text-xs" onClick={connect} disabled={busy || servers.length + fromPlugins.length === 0}>
          {busy ? 'Connecting…' : 'Connect & refresh'}
        </button>
        <button className="btn btn-ghost py-1 text-xs" data-add-local onClick={() => add(false)}>+ Add</button>
        <button className="btn btn-ghost py-1 text-xs" onClick={() => add(true)} title="A streamable-HTTP MCP endpoint (URL + optional bearer token)">+ Add URL</button>
      </>}
    >
      <div className="mt-(--q-group)">
        {servers.length === 0 && <p className="text-xs text-ink-faint">No MCP servers. Add one (e.g. <code>npx -y @modelcontextprotocol/server-filesystem .</code>).</p>}
        {servers.filter((s) => s.id !== HYPERGATE_ENTRY_ID).map((s) => {
          const st = stOf(s.id);
          return (
            <div key={s.id} data-mcp-server={s.id} className="mt-(--q-group) min-w-0 first:mt-0" data-quiet-row>
              <button type="button" className="flex min-h-11 w-full items-center gap-2 text-left text-sm" aria-expanded={editing === s.id} onClick={() => { setEditing(editing === s.id ? undefined : s.id); setRemoving(undefined); }}>
                <span className="min-w-0 flex-1 truncate font-medium">{s.name}</span>
                <span className="truncate text-xs text-ink-soft">{mcpServerWhere(s)}</span>
                <span className="text-xs text-ink-soft">{s.enabled ? tx('On') : tx('Off')}</span>
                <span className="text-xs text-accent">{tx('Details')}</span>
              </button>
              {editing === s.id && <>
              <div className="flex items-center gap-2">
                <input className={`quiet-field min-w-0 py-1 text-sm font-medium ${s.enabled ? '' : 'text-ink-faint'}`} style={{ maxWidth: 160 }} aria-label="MCP server name" value={s.name} onChange={(e) => edit(s.id, { name: e.target.value })} />
                <span className="text-xs text-ink-faint">{s.url != null ? 'http' : 'stdio'}</span>
                {st && (
                  <span className={`inline-flex items-center gap-1.5 text-xs ${st.connected ? 'text-ink-soft' : 'text-danger-text'}`} title={st.error}>
                    <StatusDot tone={st.connected ? 'success' : 'danger'} size={7} />
                    {st.connected ? `${st.tools.length} tools` : 'offline'}
                  </span>
                )}
                <div className="ml-auto flex items-center gap-2">
                  <button className="btn btn-quiet-danger" onClick={() => removing === s.id ? remove(s.id) : setRemoving(s.id)}>{removing === s.id ? tx('Confirm') : tx('Remove')}</button>
                  <input type="checkbox" aria-label={`MCP server ${s.name}`} checked={s.enabled} onChange={(e) => edit(s.id, { enabled: e.target.checked })} />
                </div>
              </div>
              {s.url != null ? (
                <div className="mt-(--q-inline) flex flex-wrap gap-2">
                  <input className="quiet-field min-w-0 py-1 font-mono text-xs" value={s.url} onChange={(e) => edit(s.id, { url: e.target.value })} placeholder="http://localhost:7777/mcp" />
                  <input className="quiet-field min-w-0 py-1 font-mono text-xs" style={{ maxWidth: 200 }} type="password" value={s.token ?? ''} onChange={(e) => edit(s.id, { token: e.target.value })} placeholder="bearer token (optional)" />
                </div>
              ) : (
                <div className="mt-(--q-inline) flex flex-wrap gap-2">
                  <input className="quiet-field min-w-0 py-1 font-mono text-xs" style={{ maxWidth: 110 }} value={s.command} onChange={(e) => edit(s.id, { command: e.target.value })} placeholder="npx" />
                  <input className="quiet-field min-w-0 py-1 font-mono text-xs" value={s.args.join(' ')} onChange={(e) => edit(s.id, { args: e.target.value.split(/\s+/).filter(Boolean) })} placeholder="-y @modelcontextprotocol/server-filesystem ." />
                </div>
              )}
              {st?.error && <p className="mt-(--q-tight) text-xs text-danger-text">{st.error}</p>}
              </>}
            </div>
          );
        })}
      </div>
      {fromPlugins.length > 0 && (
        <div data-plugin-connectors>
          <SettingsLabel>From plugins</SettingsLabel>
          {fromPlugins.map((c) => {
            const st = stOf(c.serverId);
            return (
              <SettingRow
                key={c.id}
                title={c.name}
                detail={<>From {c.pluginName} · <span className="font-mono">{c.where}</span></>}
                control={<>
                  {st && (
                    <span className={`inline-flex items-center gap-1.5 text-xs ${st.connected ? 'text-ink-soft' : 'text-danger-text'}`} title={st.error}>
                      <StatusDot tone={st.connected ? 'success' : 'danger'} size={7} />
                      {st.connected ? `${st.tools.length} tools` : 'offline'}
                    </span>
                  )}
                  <button className="btn btn-ghost quiet-row-action py-1 text-xs" onClick={() => useStore.getState().openPlugins('installed')}>
                    Manage
                  </button>
                </>}
              />
            );
          })}
        </div>
      )}
    </SettingsSection>
  );
}
