import {A2uiSurface, A2uiLitElement} from '@a2ui/lit';
import {MessageProcessor, Catalog} from '@a2ui/web_core';
import {basicCatalog} from '@a2ui/web_core/catalogs/basic/v1';
import {CommonSchemas} from '@a2ui/web_core/v1_0';
import {z} from 'zod';
import {html, nothing} from 'lit';
const api={name:'CartaoLigacao',schema:z.object({de:CommonSchemas.DynamicString,para:CommonSchemas.DynamicString,onAceitar:CommonSchemas.Action})};
class El extends A2uiLitElement{ constructor(){super();this.api=api;} render(){const p=this.controller?.props; return p?html`<div class="lig">${p.de} ⇄ ${p.para} <button @click=${p.onAceitar}>Aceitar</button></div>`:nothing;} }
customElements.define('tv-cartao-ligacao',El);
const cat=new Catalog('urn:topologia-viva:catalogo:v1','1.0',[{...api,tagName:'tv-cartao-ligacao',element:El}]);
window.TV={MessageProcessor,basicCatalog,cat,A2uiSurface};
