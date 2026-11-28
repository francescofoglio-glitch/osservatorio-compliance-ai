# Pubblicazione e funzionamento quotidiano

## Che cosa succede ogni giorno

Il workflow `.github/workflows/daily.yml` parte alle 05:17 UTC, su richiesta dal pannello Actions e ogni volta che si modifica `data/overrides.yaml`.

1. Esegue i test.
2. Raccoglie i feed delle fonti con `attiva: true` in `sources.yaml`, rispettando `robots.txt`.
3. Prefiltro con Claude Haiku 5.5 (più notizie per chiamata) e sintesi con Claude Sonnet 5.5.
4. Calcola il livello di impatto nel codice, nasconde le notizie delicate, applica gli override.
5. Controlla schema e trattini lunghi, salva i dati nel repository e pubblica `site/` su GitHub Pages.
6. Se qualcosa fallisce, apre (o aggiorna) una issue con l'etichetta `pipeline`.

## Prima configurazione (una volta sola)

1. **Chiave Anthropic.** Nel repository: Settings, Secrets and variables, Actions, nuovo secret `ANTHROPIC_API_KEY`. Oppure da terminale, scrivendo la chiave quando richiesto (non va mai nel repository né in chat):
   `gh secret set ANTHROPIC_API_KEY`
2. **GitHub Pages.** Settings, Pages, Source: GitHub Actions. Il repository deve essere pubblico (piano gratuito).
3. **Primo avvio.** Actions, "Pipeline giornaliera", Run workflow.

## Costi

- Budget: 10 euro al mese, credito prepagato senza ricarica automatica (da impostare nella console Anthropic).
- Tetto giornaliero: `budget.tetto_giornaliero_eur` in `pipeline/config.yaml` (0,33 euro), con un margine del 10% per i picchi.
- Prima di ogni chiamata si stima il costo. Se il tetto sarebbe superato la pipeline si ferma in modo ordinato: le notizie non elaborate tornano il giorno dopo.
- Il consumo reale è in `data/costi.json` e nel riepilogo di ogni esecuzione.
- Le notizie già elaborate non si pagano due volte (cache per URL canonico in `data/news` e `data/cache_pipeline.json`).
- Le notizie vecchie di più di 30 giorni non si raccolgono.
- Con il tetto attuale, al primo avvio si elaborano le notizie più importanti (fonti ufficiali per prime) e il resto arriva nei giorni seguenti.

## Notizie da rivedere

Se una sintesi non supera la validazione dopo un secondo tentativo, la notizia finisce in `data/cache_pipeline.json` sotto `da_rivedere`, con il motivo, e non viene più rielaborata. Per riprovarla, togliere il suo id da quel file.
