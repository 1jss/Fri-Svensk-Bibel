const path = require('path');

module.exports = {
  root: __dirname,
  data: {
    bibles: {
      fsbXml: path.join(__dirname, 'data/bibles/FSB.xml'),
      xml1917: path.join(__dirname, 'data/bibles/1917.xml'),
    },
    greek: {
      morph: path.join(__dirname, 'data/greek/nestle1904-morph.tsv'),
      verses: path.join(__dirname, 'data/greek/nestle1904-verses.tsv'),
      bookMap: path.join(__dirname, 'data/greek/osis_to_fsb.json'),
    },
    translation: {
      status: path.join(__dirname, 'data/translation/status.json'),
      glossaryNt: path.join(__dirname, 'data/translation/glossary-nt.tsv'),
      glossaryOt: path.join(__dirname, 'data/translation/glossary-ot.tsv'),
      notes: path.join(__dirname, 'data/translation/notes.tsv'),
      notesXml: path.join(__dirname, 'data/translation/notes.xml'),
    },
  },
};
