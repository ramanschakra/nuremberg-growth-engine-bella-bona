// Copies the public half of settings.json next to the page. The rules stay behind.
import {readFileSync, writeFileSync} from "node:fs";
const {page} = JSON.parse(readFileSync(new URL("settings.json", import.meta.url), "utf8"));
if (!page.cities[page.city]) throw Error("settings.json: page.city is not one of page.cities");
if (!/@/.test(page.contact.email)) throw Error("settings.json: the privacy note needs a contact email");
writeFileSync(new URL("public/settings.mjs", import.meta.url), "export default " + JSON.stringify(page) + ";\n");
