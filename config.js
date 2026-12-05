const path = require('path');

module.exports = {
  root: __dirname,
  data: {
    bibles: {
      fsbXml: path.join(__dirname, 'data/bibles/FSB.xml'),
      xml1917: path.join(__dirname, 'data/bibles/1917.xml'),
    },
  },
};
