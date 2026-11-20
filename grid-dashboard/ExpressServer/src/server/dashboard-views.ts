import express, {Router} from 'express';
import * as path from 'path';

export function createDashboardViews(options: {
    api: Router;
    publicDir?: string;
    legacyDir?: string;
}): Router {
    const publicDir = options.publicDir || path.join(__dirname, '..', 'public');
    const legacyDir = options.legacyDir || path.join(__dirname, '..', 'legacy-public');
    const views = Router({strict: true});

    // Keep redirects relative: HA ingress may prepend a path not visible here.
    views.get('/2', (req, res) => {
        const query = req.originalUrl.indexOf('?');
        res.redirect(302, '2/' + (query < 0 ? '' : req.originalUrl.slice(query)));
    });

    // Browser controllers resolve APIs relative to the selected view's URL.
    // Reuse one router instance so request gates and service policy stay shared.
    views.use('/2', options.api, express.static(publicDir));
    views.use('/ui', options.api, express.static(legacyDir), express.static(publicDir));
    views.use('/', options.api, express.static(legacyDir), express.static(publicDir));
    return views;
}
