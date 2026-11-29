import { test } from "node:test";
import assert from "node:assert/strict";
import { componentHarness, elements, text } from "./component-harness.ts";
import { assessmentFixture } from "./assessment-fixture.ts";
import type { PostCategory } from "../src/contracts.ts";

test("parent insights show five outcomes and home guidance without technical prediction fields", async () => {
  const categories: PostCategory[] = [
    "Delay",
    "Slight Delay",
    "Average",
    "Slight Advance",
    "Highly Advance",
  ];
  for (const category of categories) {
    const f = assessmentFixture();
    const child = {
      ...f.child,
      allow_parent_predictions: true,
      allow_parent_view_eccd_pre: true,
    };
    let requests = 0;
    const harness = componentHarness("AssessmentScreens.tsx", {
      "./resources": {
        useResource: () => ({
          data: {
            pre_complete: true,
            allow_parent_predictions: true,
            is_published: true,
          },
          reload: async () => {},
        }),
        Feedback: "Feedback",
      },
      "./session": {
        session: {
          request: async () => {
            requests++;
            return {
              predicted_post_interpretation: category,
              prediction_status: "available",
              baseline_domains: [],
              confidence_percentages: { [category]: 100 },
              interpretation_note: "PRIVATE_TECHNICAL_NOTE",
              research_notice: "PRIVATE_RESEARCH_METRICS",
              interventions: [
                {
                  domain: "GM",
                  name: "Gross Motor",
                  tier: "Delay",
                  goal: "Practise playfully.",
                  home_activity: "Try movement together.",
                  practice: "A few minutes daily.",
                  scaffolding: "Encourage small steps.",
                  review_days: 7,
                  success_check: "Moves comfortably.",
                  source_url: "https://www.deped.gov.ph/",
                },
              ],
            };
          },
        },
      },
    });
    const screen = harness.mount("InsightsTab", {
      child,
      refreshChildren: async () => {},
    });
    screen.render();
    const button = elements(screen.render()).find(
      (node) => node.props.title === "Generate insights",
    );
    assert.ok(button);
    assert.equal(button.props.disabled, false);
    assert.equal(requests, 0);
    (button.props.onPress as () => void)();
    await new Promise<void>((resolve) => setImmediate(resolve));
    const tree = screen.render();
    const badges = elements(tree).filter((node) => node.type === "Badge");
    assert.equal(
      text(badges.find((node) => node.props.icon === "insights")),
      category,
    );
    for (const label of categories)
      assert.ok(badges.some((node) => text(node) === label));
    assert.equal(
      new Set(
        badges
          .filter((node) => categories.includes(text(node) as PostCategory))
          .map((node) => node.props.color),
      ).size,
      5,
    );
    assert.doesNotMatch(
      text(tree),
      /PRIVATE_|confidence|probabilit|F1|accuracy|sensitivity|%/i,
    );
    const toggle = elements(tree).find((node) => node.type === "Pressable");
    assert.ok(toggle);
    (toggle.props.onPress as () => void)();
    assert.match(text(screen.render()), /Try movement together/);
    assert.equal(requests, 1);
    screen.unmount();
  }
});
