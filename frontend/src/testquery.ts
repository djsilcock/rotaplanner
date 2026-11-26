import { graphql, ResultOf } from "./graphql";

const myQuery = graphql(`
  query MyQuery {
    activities {
      id
      name
      activityStart
      activityFinish
    }
  }
`);

type MyQueryResult = ResultOf<typeof myQuery>;

let result: MyQueryResult;

result.activities.map((activity) => ({
  id: activity.id,
  name: activity.name,
  activityStart: activity.activityStart,
  activityFinish: activity.activityFinish,
}));
