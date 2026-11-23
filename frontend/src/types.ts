import * as v from "valibot";

export const LocationSchema = v.object({
  id: v.union([v.string(), v.null()]),
  name: v.string(),
});

export const StaffSkillSchema = v.object({
  id: v.string(),
  name: v.string(),
});

export const StaffSchema = v.object({
  id: v.union([v.string(), v.null()]),
  name: v.string(),
  skills: v.array(StaffSkillSchema),
});

export const ActivitySchema = v.pipe(
  v.object({
    id: v.string(),
    name: v.string(),
    activity_start: v.string(),
    activity_finish: v.string(),
    location_id: v.union([v.string(), v.null()]),
    status: v.string(),
    roles: v.array(v.object({ name: v.string() })),
    assignments: v.array(
      v.pipe(
        v.object({
          id: v.number(),
          staff_id: v.string(),
          clash: v.boolean(),
        }),
        v.check((input) => input.id > 0, "ID must be greater than 0"),
      ),
    ),
  }),
  v.forward(
    v.partialCheck(
      [["activity_start"], ["activity_finish"]],
      (input) => input.activity_start <= input.activity_finish,
      "Activity start must be before activity finish",
    ),
    ["activity_finish"],
  ),
);
export type Location = v.InferInput<typeof LocationSchema>;
export type Staff = v.InferInput<typeof StaffSchema>;
export type StaffSkill = v.InferInput<typeof StaffSkillSchema>;
export type Activity = v.InferInput<typeof ActivitySchema>;
