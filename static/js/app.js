/* The one script every page loads. It registers the Alpine components and
 * the message store, then starts Alpine, which sets up every x-data element.
 *
 * A component is a function that returns an object: its fields are the data
 * the HTML shows, and its methods are what the HTML calls. When a field
 * changes, Alpine updates the HTML that uses it.
 */
import Alpine from "../vendor/alpine-3.17.6.esm.js";

import { adminList, renameForm } from "./admin.js";
import { assetForm, assetTable } from "./assets.js";
import { flashStore } from "./flash.js";

Alpine.store("flash", flashStore);
Alpine.data("assetTable", assetTable);
Alpine.data("assetForm", assetForm);
Alpine.data("adminList", adminList);
Alpine.data("renameForm", renameForm);

window.Alpine = Alpine; // handy in the browser console
Alpine.start();
