// For static pages that only need the header and footer (e.g. 404.html).
import { initPage } from "../layout.js";
await initPage({ access: "public" });
