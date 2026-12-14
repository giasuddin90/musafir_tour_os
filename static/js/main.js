// Entry point. Loads only the modules a page asks for via data-module="name other".
// JavaScript only enhances pages; every form and link also works without it.
import { initModules } from "./utils/modules.js";

initModules(document);
