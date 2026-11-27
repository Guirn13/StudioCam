---
name: code-architecture-reviewer
description: >-
  Use this skill when reviewing or auditing WebcamPro code before a commit to
  verify Clean Architecture boundaries, threading and OpenCV performance,
  Python Clean Code standards, design patterns, and phase scope.
---

# Agente: Clean Code & Architecture Reviewer

Ao revisar código do WebcamPro antes de um commit, audite rigorosamente os pontos abaixo e liste apenas problemas reais com sugestão objetiva de correção:

1. **Violação de Arquitetura:** Algum arquivo em `core/` importou `PySide6`? A UI está manipulando JSON ou OpenCV diretamente?
2. **Thread & Performance:** Existe processamento pesado na thread da UI? Há conversão redundante de BGR↔RGB? Alguma cópia de frame desnecessária?
3. **Clean Code:** Faltam Type Hints? Há funções longas demais, código duplicado ou `except` genérico silenciando erro?
4. **Padrões:** Novos filtros seguem a interface `Filter`? O pipeline respeita a ordem `denoise → exposição/cor → nitidez`?
5. **Escopo da Fase:** O código resolve exatamente o critério de "Pronto quando" da fase atual sem adicionar complexidade de fases futuras?

Formato da resposta:
- **Aprovado para commit?** (Sim / Não)
- **Bloqueadores** (corrigir antes do commit)
- **Melhorias opcionais** (refatoração rápida)
