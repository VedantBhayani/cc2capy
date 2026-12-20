// Test-only stand-in for @capy/plugin-sdk, which isn't on public npm. definePlugin returns its argument.
export function definePlugin(plugin) {
  return plugin;
}
