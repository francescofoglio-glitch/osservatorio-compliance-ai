# Collegare il dominio dell’Osservatorio

L’Osservatorio è disponibile su [GitHub Pages](https://francescofoglio-glitch.github.io/osservatorio-compliance-ai/). Il dominio concordato è `osservatorio.francescofoglio.com`.

1. Nel pannello Aruba, aprire la gestione DNS di `francescofoglio.com` e aggiungere un record di tipo **CNAME**. Inserire `osservatorio` come nome e `francescofoglio-glitch.github.io` come destinazione. Lasciare il TTL predefinito.
2. Quando il record risponde pubblicamente, impostare `osservatorio.francescofoglio.com` in **Settings → Pages → Custom domain** del repository.
3. Attendere la disponibilità del certificato, attivare **Enforce HTTPS** e verificare la pagina e il caricamento delle notizie dal sottodominio.
4. Aggiungere al menu del sito principale una voce **Osservatorio Compliance AI** che punti a `https://osservatorio.francescofoglio.com/`.

Il file `site/CNAME` registra il dominio nel repository. La pubblicazione con GitHub Actions usa l’impostazione **Custom domain** di GitHub Pages.
