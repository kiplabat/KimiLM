// 2.69.0: an app beside a chat. Work asked for in an app goes on in a chat, and work from a chat in an app; both stand
// next to each other in the window. The app's screen is the kept one (App.tsx), so going back and forth loses nothing.
import { createContext, useContext, useSyncExternalStore } from "react";

type State = { shown: Record<string, string>; hidden: Record<string, boolean>; alive: string[]; last: Record<string, string> };
let state: State = { shown: {}, hidden: {}, alive: [], last: {} };        // shown: chat -> app; last: app -> chat
const heard = new Set<() => void>();
const set = (next: Partial<State>) => { state = { ...state, ...next }; heard.forEach((f) => f()); };

export const showBeside = (chat: string, app: string) => set({ shown: { ...state.shown, [chat]: app }, hidden: { ...state.hidden, [chat]: false }, last: { ...state.last, [app]: chat } });
export const hideBeside = (chat: string) => { const { [chat]: _, ...shown } = state.shown; set({ shown, hidden: { ...state.hidden, [chat]: true } }); };
export const appAlive = (app: string, yes: boolean) => set({ alive: yes ? [...state.alive.filter((a) => a !== app), app] : state.alive.filter((a) => a !== app) });
/** A linked chat was opened: its app stands beside it when it is running already and was not closed there. */
export const offerBeside = (chat: string, app: string) => { if (!state.hidden[chat] && !state.shown[chat] && state.alive.includes(app)) showBeside(chat, app); };
export const useBesideState = () => useSyncExternalStore((f) => { heard.add(f); return () => heard.delete(f); }, () => state);

/** What the screen of an app learns when it stands beside a chat. */
export const Beside = createContext<{ chat: string } | null>(null);
export const useBeside = () => useContext(Beside);

/** Talk that a virtual test bench can do something with (the engine's Apps.USE_WORDS). */
export const LAB_WORDS = /\b(kimi ?lab|simulat\w*|circuits?|schematic|pcb|op-?amp|mosfet|buck converter|charger|wind tunnel|aerodynamic\w*|drag coefficient|downforce|wind turbine|silencer|heat ?sink|stress test|strength test|3d print\w*|supersonic|hypersonic|shock ?waves?|sonic boom|mach \d+|rocket (?:engine|nozzle|motor)s?|heat ?shields?|re-?entry|spacecraft|jet engines?|turbofan|ramjet|scramjet|propellers?|turbine blades?|battery cells?|composite (?:layup|laminate|panel)s?|heat pipes?|cold plate|specific impulse|nuclear (?:reactor|power|plant|energy|safety|fuel|accident)s?|reactor core|chain reaction|control rods?|fission|enrichment of uranium|spent fuel|steam generator|steam turbine|containment building|core melt\w*|meltdown|radionuclides?|radioactiv\w*|fallout|gamma shield\w*|radiation (?:shield\w*|dose)|becquerels?|sieverts?|defen[cs]e in depth|caesium-137|iodine-131)\b/i;
