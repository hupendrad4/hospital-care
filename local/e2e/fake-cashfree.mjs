// A stand-in for Cashfree's test service, made from its documents. Only for this Mac.
import { createServer } from "node:http";

const links = {};
const port = 4199;
createServer(async (request, response) => {
  let body = "";
  for await (const part of request) body += part;
  const path = request.url.split("?")[0].split("/").filter(Boolean);
  const send = (data, status = 200, type = "application/json") => {
    response.writeHead(status, { "content-type": type });
    response.end(type === "application/json" ? JSON.stringify(data) : data);
  };
  // The page where the patient pays.
  if (path[0] === "pay") {
    const link = links[path[1]];
    if (!link) return send("Unknown", 404, "text/plain");
    if (path[2] === "done") {
      link.link_status = "PAID";
      link.link_amount_paid = link.link_amount;
      const back = link.link_meta?.return_url;
      return back
        ? (response.writeHead(302, { location: back }), response.end())
        : send("<h1>Payment done</h1>", 200, "text/html");
    }
    return send(
      `<h1>Test payment</h1><p>${link.link_purpose}: Rs ${link.link_amount}</p><a href="/pay/${path[1]}/done">Pay</a>`,
      200,
      "text/html",
    );
  }
  if (!request.headers["x-client-id"] || !request.headers["x-api-version"])
    return send({ code: "request_failed", message: "authentication" }, 401);
  if (request.method === "POST" && path.at(-1) === "links") {
    const data = JSON.parse(body);
    links[data.link_id] = {
      ...data,
      link_status: "ACTIVE",
      link_amount_paid: 0,
      link_url: `http://localhost:${port}/pay/${data.link_id}`,
    };
    return send(links[data.link_id]);
  }
  if (path.includes("orders") && path.at(-1) === "payments")
    return send([
      { cf_payment_id: `cf${Date.now()}`, payment_status: "SUCCESS", bank_reference: "UTR900100" },
    ]);
  const link = links[path[path.indexOf("links") + 1]];
  if (!link) return send({ code: "link_not_found" }, 404);
  if (path.at(-1) === "orders") return send([{ order_id: `order-${link.link_id}` }]);
  if (path.at(-1) === "cancel") {
    if (link.link_status !== "ACTIVE") return send({ code: "link_not_active" }, 409);
    link.link_status = "CANCELLED";
  }
  send(link);
}).listen(port, "0.0.0.0", () => console.log("ready"));
