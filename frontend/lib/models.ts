import type { Agent, Provider } from "@/lib/api";

export const customModel = "__custom_model__";

export function providerFor(agent: Agent | undefined, providers: Provider[]) {
  return providers.find((provider) => provider.provider === agent?.provider);
}

export function agentReady(agent: Agent | undefined, providers: Provider[]) {
  return !!agent?.model?.trim() && !!providerFor(agent, providers)?.configured;
}

export function agentModelLabel(agent: Agent, providers: Provider[]) {
  const provider = providerFor(agent, providers);
  return provider ? `${provider.name} · ${agent.model}` : "Provider not configured";
}
