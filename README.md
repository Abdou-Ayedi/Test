# Tests d integration assistes par IA

Projet de demonstration de la generation de tests d integration avec Python, pytest et `unittest.mock`.

## Architecture

- `src/` : `OrderService` et contrat `PaymentGateway`.
- `tests/manual/` : tests d integration manuels de reference.
- `ai/` : prompt, JSON Schema et exporteur vers pytest.
- `tests/generated/` : suite pytest produite depuis les specifications JSON.
- `tests/test_interface_defects.py` : defaut d interface volontairement injecte.
- `eval/evaluate.py` : calcul des temps, de la stabilite et des defauts detectes.

## Execution

```powershell
python -m pip install -r requirements.txt
python ai/export_tests.py
python -m pytest -q
python eval/evaluate.py
```

Le rapport d evaluation est produit dans `reports/evaluation.json`.

## Dashboard React

Le tableau de bord local permet de lancer le pipeline, de suivre ses étapes et
de consulter les résultats et les explications en direct.

```powershell
npm install --prefix dashboard
npm run dev --prefix dashboard
```

Ouvrir ensuite `http://127.0.0.1:5173`. Pour générer de nouveaux scénarios,
installez/lancez Ollama, puis récupérez le modèle Qwen utilisé par défaut :

```powershell
ollama pull qwen2.5-coder:1.5b
```

Le dashboard détecte si Ollama et le modèle sont disponibles. Vous pouvez
configurer `OLLAMA_HOST` et `OLLAMA_MODEL` dans l’environnement ou dans `.env`,
puis activer « Régénérer avec l’IA ». Par défaut, le parcours réutilise les
spécifications déjà présentes dans `ai/generated_specs.json`.
L’application React et son API Python ne sont accessibles que depuis la
machine locale. Les rapports restent produits dans `reports/`.

## Cycle IA

1. Envoyer `ai/prompt.txt` et `ai/schema.json` a un modele.
2. Conserver sa sortie JSON et valider sa structure.
3. Executer `python ai/export_tests.py` pour exporter les cas en pytest.
4. Executer les tests generes et analyser les echecs.
5. Mesurer la stabilite sur plusieurs executions et documenter les corrections.

## Metriques

- `interface_detection_rate` : defauts d interface detectes / defauts injectes.
- `stability` : executions reussies / executions totales.
- Temps de suite generee compare au temps de suite manuelle.
- Taux de validite : cas executables sans modification / cas generes.
