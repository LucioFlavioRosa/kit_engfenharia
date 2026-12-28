import { createServer } from 'node:http';
const port: number = 8080;
createServer(async (_, res) => {
  try {
    const response = await fetch('http://backend:8000');
    res.end(await response.text());
  } catch {
    res.writeHead(503).end();
  }
}).listen(port, '0.0.0.0');
