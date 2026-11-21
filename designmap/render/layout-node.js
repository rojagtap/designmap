'use strict';
const fs = require('node:fs');
const ELK = require('./vendor/elk/elk.bundled.js');
const layout = require('./layout.js');
layout.prepare(JSON.parse(fs.readFileSync(0,'utf8')),ELK).then(data => {
  process.stdout.write(JSON.stringify(data));
}).catch(error => {console.error(error);process.exitCode = 1;});
