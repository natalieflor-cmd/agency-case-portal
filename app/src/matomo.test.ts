import { maskPii } from "./matomo";

describe("maskPii", () => {
  it("masks record ids in client paths", () => {
    expect(maskPii("/clients/123")).toBe("/clients/:id");
  });

  it("masks record ids in nested paths", () => {
    expect(maskPii("/clients/123/cases")).toBe("/clients/:id/cases");
    expect(maskPii("/cases/45/updates")).toBe("/cases/:id/updates");
  });

  it("masks multiple ids in a single path", () => {
    expect(maskPii("/clients/12/dependents/34")).toBe(
      "/clients/:id/dependents/:id"
    );
  });

  it("leaves paths without ids untouched", () => {
    expect(maskPii("/clients")).toBe("/clients");
    expect(maskPii("/login")).toBe("/login");
  });
});
