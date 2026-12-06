import { ROUTES } from "@/generic/data/routes";
import routesFixture from "../../../fixtures/routes.json";

test("the TypeScript route table equals the dump of web/routes.py", () => {
  expect(ROUTES).toEqual(routesFixture);
});
