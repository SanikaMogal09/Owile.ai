import { getCurrentWebview } from "@tauri-apps/api/webview";
import ToggleBar from "./ToggleBar";
import Home from "./Home";

// ponytail: route by Tauri window label — same bundle, two windows.
export default function App() {
  const isToggle = getCurrentWebview().label === "toggle-bar";
  return isToggle ? <ToggleBar /> : <Home />;
}
