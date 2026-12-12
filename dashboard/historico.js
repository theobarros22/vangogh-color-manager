// SPDX-License-Identifier: Apache-2.0
// Histórico linear de receitas, com a mesma regra de vangogh.pilha.Historico:
// revisão nova só quando o hash canônico muda; alterar depois de desfazer descarta o refazer.
(function (root) {
  "use strict";
  const R = typeof module === "object" && module.exports ? require("./receita.js") : root.VanGoghReceita;

  class History {
    constructor(initial, label = "") {
      this.states = [{ recipe: R.validate(initial), hash: R.hash(initial), label }];
      this.pos = 0;
    }
    get current() { return this.states[this.pos]; }
    get revision() { return this.pos + 1; }
    get canUndo() { return this.pos > 0; }
    get canRedo() { return this.pos + 1 < this.states.length; }
    change(recipe, label = "") {
      const h = R.hash(recipe);
      if (h === this.current.hash) return false;
      this.states.splice(this.pos + 1);
      this.states.push({ recipe: R.validate(recipe), hash: h, label });
      this.pos++;
      return true;
    }
    undo() { if (!this.canUndo) throw new RangeError("nada para desfazer"); this.pos--; return this.current; }
    redo() { if (!this.canRedo) throw new RangeError("nada para refazer"); this.pos++; return this.current; }
  }

  if (typeof module === "object" && module.exports) module.exports = { History };
  else root.VanGoghHistorico = { History };
})(typeof globalThis !== "undefined" ? globalThis : this);
