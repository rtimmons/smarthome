import cors from 'cors';
import express from 'express';
import morgan from 'morgan';
import * as path from 'path';
import serveFavicon from 'serve-favicon';

// The below value matches with stop in package.json.
process.title = 'smhexprsrv';

import { appConfig } from './config';
import { createDashboardViews } from './dashboard-views';
import { hass } from './hass';
import { installGracefulShutdown } from './graceful-shutdown';
import { ledgrid } from './ledgrid';
import { redirs } from './redirs';
import { sonos } from './sonos';

const app = express();
const publicDir = path.join(__dirname, '..', 'public');

// Community middle-ware.
app.use(morgan('tiny'));
app.use(express.json()); // support json encoded bodies
app.use(express.urlencoded({ extended: true })); // support encoded bodies
app.use(cors());

app.use(serveFavicon(path.join(publicDir, 'favicon.ico')));

const api = express.Router();
api.use(redirs, sonos, hass, ledgrid);

// Original emoji view at / and /ui; revised action-based view at /2/.
app.use(createDashboardViews({api, publicDir}));

// Run the thing.
const server = app.listen(appConfig.port, () =>
    console.log(`Listening on port ${appConfig.port}!`)
);
installGracefulShutdown(server, { service: 'grid-dashboard' });
