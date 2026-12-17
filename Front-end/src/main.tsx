import "./fonts.css";
import { createRoot } from "react-dom/client";
import App from "./App";

// ponytail: one bundle, two windows — App routes by webview label.
createRoot(document.getElementById("root")!).render(<App />);
