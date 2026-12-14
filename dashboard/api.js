// A standalone development dashboard on 8080 talks to the API on 8002.
const API_BASE = location.port === '8080' && !location.pathname.startsWith('/dashboard/')
    ? location.protocol + '//' + location.hostname + ':8002/api/v1'
    : '/api/v1';
