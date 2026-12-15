/** @odoo-module **/
/* global Chart */

import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { loadBundle } from "@web/core/assets";
import { Component, onMounted, onWillUnmount, proxy, onWillStart } from "@odoo/owl";

// A trainer with this many sessions (or more) today is shown as "Overloaded".
const TRAINER_OVERLOAD_THRESHOLD = 5;

/**
 * Fitness Center Dashboard — Compact OWL v3 Component (Odoo 20.0)
 * Offers a management-focused real-time analytics interface with 5 key charts,
 * collapsible filters, and top 5 operational lists.
 */
export class FitnessDashboard extends Component {
    static template = "fitness_center_saas.FitnessDashboard";

    /**
     * Component initialization and setup lifecycle hook.
     * Registers services, configures OWL reactive state, and handles auto-refresh timers.
     */
    setup() {
        this.orm = useService("orm");
        this.actionService = useService("action");
        this.charts = {};
        this.currencyCode = "USD";

        onWillStart(async () => {
            await loadBundle("web.chartjs_lib");
            await this._loadCurrency();
        });

        // OWL v3 reactive state configuration
        this.state = proxy({
            loading: true,
            showAdvancedFilters: false,
            today: this._formatDateDisplay(new Date()),
            lastRefreshed: "",
            lastError: "",
            // Filter Bar State
            filters: {
                dateStart: "",
                dateEnd: "",
            },
            attendanceDashArray: "0 132",
            kpi: {
                activeMembers: 0,
                totalEnrollments: 0,
                mrr: "$0",
                sessionsToday: 0,
                attendanceRate: "0%",
                expiringSoon: 0,
                activeClasses: 0,
                availableEquipment: 0,
                trainerUtilization: "0%",
            },
            enrollmentByStatus: [],
            membershipPlans: [],
            // Operational panels data stores (Limited to 5)
            upcomingExpiries: [],
            todaySchedule: [],
            trainerAvailability: [],
            classOpenings: [],
            equipmentAlerts: [],
            availableEquipmentIds: [],
            underMaintenanceIds: [],
            // Compact Insights Panel (4 metrics)
            insights: {
                topTrainer: "—",
                topTrainerId: false,
                highestPlan: "—",
                highestPlanId: false,
                renewalRate: "0%",
                equipUtilization: "0%",
            },
            // Data stores for 5 charts
            chartsData: {
                planPopularity: [],
                revenueTrend: [],
                classUtilization: [],
                equipmentStatus: [],
            }
        });

        // Auto Refresh Interval Setup (Every 30 seconds)
        this.refreshInterval = setInterval(() => {
            this.loadDashboardData(true); // silent refresh
        }, 30000);

        onMounted(() => {
            this.loadDashboardData();
        });

        onWillUnmount(() => {
            this._destroyCharts();
            if (this.refreshInterval) {
                clearInterval(this.refreshInterval);
            }
        });
    }

    /**
     * Safely destroys all Chart.js instances to avoid memory leaks.
     */
    _destroyCharts() {
        Object.values(this.charts).forEach((chart) => {
            if (chart) chart.destroy();
        });
        this.charts = {};
    }

    /**
     * Toggles the visibility state of advanced search filter panel.
     */
    toggleAdvancedFilters() {
        this.state.showAdvancedFilters = !this.state.showAdvancedFilters;
    }

    // ─────────────────────────────────────────────────────────────
    //  Interactive Filter Bar Handlers
    // ─────────────────────────────────────────────────────────────

    /**
     * Handles date input changes and triggers reactive dashboard reloads.
     * @param {string} name - The filter state variable to update (e.g. dateStart, dateEnd).
     * @param {Event} ev - The input change event.
     */
    onFilterChange(name, ev) {
        let val = ev.target.value;
        this.state.filters[name] = val;
        this.loadDashboardData(true);
    }

    /**
     * Resets date filter states and triggers dashboard silent reloads.
     */
    clearFilters() {
        this.state.filters = proxy({
            dateStart: "",
            dateEnd: "",
        });
        const inputs = document.querySelectorAll(".fc_filter_item input, .fc_filter_item_vertical input");
        inputs.forEach(i => i.value = "");

        this.loadDashboardData(true);
    }

    // ─────────────────────────────────────────────────────────────
    //  Domain Helper Functions (Dynamic filtering propagation)
    // ─────────────────────────────────────────────────────────────

    /**
     * Combines base criteria with selected dates to build the enrollment search domain.
     * @param {Array} baseDomain - The base criteria array.
     * @returns {Array} Compiled Odoo search domain.
     */
    _getEnrollmentDomain(baseDomain = []) {
        const domain = [...baseDomain];
        if (this.state.filters.dateStart) {
            domain.push(["x_studio_start_date", ">=", this.state.filters.dateStart]);
        }
        if (this.state.filters.dateEnd) {
            domain.push(["x_studio_start_date", "<=", this.state.filters.dateEnd]);
        }
        return domain;
    }

    /**
     * Combines base criteria with selected dates to build the training sessions search domain.
     * @param {Array} baseDomain - The base criteria array.
     * @returns {Array} Compiled Odoo search domain.
     */
    _getSessionsDomain(baseDomain = []) {
        const domain = [...baseDomain];
        if (this.state.filters.dateStart) {
            domain.push(["x_studio_date", ">=", this.state.filters.dateStart]);
        }
        if (this.state.filters.dateEnd) {
            domain.push(["x_studio_date", "<=", this.state.filters.dateEnd]);
        }
        return domain;
    }

    _getClassesDomain(baseDomain = []) {
        return baseDomain;
    }

    _getEquipmentDomain(baseDomain = []) {
        return baseDomain;
    }

    _getOpenMaintenanceDomain() {
        return [
            ["close_date", "=", false],
            ["equipment_id", "!=", false],
            ["state", "not in", ["done", "cancelled"]],
            ["stage_id.fold", "=", false],
        ];
    }

    // ─────────────────────────────────────────────────────────────
    //  Data Loading
    // ─────────────────────────────────────────────────────────────

    /**
     * Records a non-fatal dashboard error and notifies the user on interactive loads.
     * @param {string} context - Label of the failing operation.
     * @param {Error} error - The caught error.
     * @param {boolean} [notify=false] - Whether to show a warning toast.
     */
    _reportError(context, error, notify = false) {
        const detail = error?.message || String(error || "Unknown error");
        this.state.lastError = `${context}: ${detail}`;
        if (notify) {
            this.env.services?.notification?.add(
                `Unable to load ${context}. Please try refreshing.`,
                { type: "warning" }
            );
        }
    }

    /**
     * Executes an async dashboard loader and returns a fallback value on failure.
     * @param {string} context - Label of the operation.
     * @param {Function} loaderFn - Async function to run.
     * @param {*} fallback - Value returned if loaderFn fails.
     */
    async _safeLoad(context, loaderFn, fallback) {
        try {
            return await loaderFn();
        } catch (error) {
            this._reportError(context, error);
            return fallback;
        }
    }

    /**
     * Main controller method to load all KPI, operational lists, and charts data from Odoo backend.
     * @param {boolean} [silent=false] - If true, skips loading overlay rendering.
     */
    async loadDashboardData(silent = false) {
        if (!silent) {
            this.state.loading = true;
        }
        this.state.lastError = "";
        try {
            await Promise.all([
                this._loadKPIs(),
                this._loadEnrollmentByStatus(),
                this._loadMembershipPlans(),
                this._loadUpcomingExpiries(),
                this._loadTodaySchedule(),
                this._loadTrainerAvailability(),
                this._loadClassOpenings(),
                this._loadEquipmentAlerts(),
                this._loadChartsData(),
            ]);
            await this._loadAdvancedInsights();
            this.state.lastRefreshed = this._formatTimeDisplay(new Date());
        } catch (error) {
            this._reportError("dashboard data", error, !silent);
        } finally {
            this.state.loading = false;
            setTimeout(() => this._initCharts(), 150);
        }
    }

    /**
     * Queries Odoo database to count active members, MRR, sessions, classes, and available equipment.
     */
    async _loadKPIs() {
        const todayStr = this._todayString();

        const today = new Date();
        const sevenDaysLater = new Date();
        sevenDaysLater.setDate(today.getDate() + 7);
        const sevenDaysLaterStr = `${sevenDaysLater.getFullYear()}-${String(sevenDaysLater.getMonth() + 1).padStart(2, "0")}-${String(sevenDaysLater.getDate()).padStart(2, "0")}`;

        const enrollmentDomainActive = this._getEnrollmentDomain([["x_studio_status", "=", "Active"]]);
        const enrollmentDomainAll = this._getEnrollmentDomain([]);
        const sessionsDomainToday = this._getSessionsDomain([["x_studio_date", "=", todayStr]]);
        const classesDomainActive = this._getClassesDomain([["x_studio_selection_1", "=", "Active"]]);
        const enrollmentDomainExpiring = this._getEnrollmentDomain([
            ["x_studio_status", "=", "Active"],
            ["x_studio_end_date", ">=", todayStr],
            ["x_studio_end_date", "<=", sevenDaysLaterStr]
        ]);

        const [activeEnr, totalEnr, sessCount, activeClasses, expiringSoonCount] =
            await Promise.all([
                this.orm.searchCount("x_enrollment", enrollmentDomainActive),
                this.orm.searchCount("x_enrollment", enrollmentDomainAll),
                this.orm.searchCount("x_training_sessions", sessionsDomainToday),
                this.orm.searchCount("x_fitness_classes", classesDomainActive),
                this.orm.searchCount("x_enrollment", enrollmentDomainExpiring),
            ]);

        const equipStats = await this._safeLoad("equipment availability", async () => {
            const allEquip = await this.orm.searchRead("maintenance.equipment", [], ["id"]);
            const busyEquipIds = await this.orm.searchRead(
                "maintenance.request",
                this._getOpenMaintenanceDomain(),
                ["equipment_id"]
            );
            const busyIds = new Set(busyEquipIds.map(r => r.equipment_id[0]));
            const availEquipList = allEquip.filter(e => !busyIds.has(e.id));
            return {
                availEquip: availEquipList.length,
                availableIds: availEquipList.map(e => e.id),
                busyIdsList: Array.from(busyIds),
            };
        }, { availEquip: 0, availableIds: [], busyIdsList: [] });
        const { availEquip, availableIds, busyIdsList } = equipStats;
        this.state.availableEquipmentIds = availableIds;
        this.state.underMaintenanceIds = busyIdsList;

        // MRR — monthly recurring revenue of the Active enrollments in scope:
        // monthly fee of the plan + fitness class + personal training of each one.
        const monthlyRevenue = await this._safeLoad("monthly recurring revenue", async () => {
            const activeEnrollments = await this.orm.searchRead(
                "x_enrollment",
                enrollmentDomainActive,
                ["x_studio_membership_plan", "x_studio_fitness_class", "x_studio_personal_training"]
            );
            const sources = [
                ["x_membership_plans", "x_studio_membership_plan"],
                ["x_fitness_classes", "x_studio_fitness_class"],
                ["x_personal_training", "x_studio_personal_training"],
            ];
            let total = 0;
            for (const [model, field] of sources) {
                const counts = {};
                for (const enr of activeEnrollments) {
                    if (enr[field]) {
                        counts[enr[field][0]] = (counts[enr[field][0]] || 0) + 1;
                    }
                }
                const ids = Object.keys(counts).map(Number);
                if (!ids.length) {
                    continue;
                }
                const records = await this.orm.read(model, ids, ["x_studio_value"]);
                for (const rec of records) {
                    total += (rec.x_studio_value || 0) * counts[rec.id];
                }
            }
            return total;
        }, 0);

        // Attendance Rate
        const attendanceStats = await this._safeLoad("today's attendance", async () => {
            let rate = 0;
            const ids = [];
            const todaySessions = await this.orm.searchRead(
                "x_training_sessions",
                sessionsDomainToday,
                ["x_studio_status", "x_studio_trainer_1_1"]
            );
            if (todaySessions.length > 0) {
                let attended = 0;
                for (const s of todaySessions) {
                    if (s.x_studio_status === "In Progress" || s.x_studio_status === "Completed") {
                        attended++;
                    }
                    if (s.x_studio_trainer_1_1 && s.x_studio_trainer_1_1[0]) {
                        ids.push(s.x_studio_trainer_1_1[0]);
                    }
                }
                rate = Math.round((attended / todaySessions.length) * 100);
            }
            return { attendanceRate: rate, trainerIds: [...new Set(ids)] };
        }, { attendanceRate: 0, trainerIds: [] });
        const { attendanceRate, trainerIds } = attendanceStats;

        // Trainer Utilization — trainers working today / all trainers
        // (only employees assigned as trainer/instructor, not every employee)
        const trainerUtilization = await this._safeLoad("trainer utilization", async () => {
            const allTrainerIds = await this._getTrainerIds(trainerIds);
            const utilization = allTrainerIds.length > 0
                ? Math.round((trainerIds.length / allTrainerIds.length) * 100)
                : 0;
            return Math.min(100, utilization);
        }, 0);

        this.state.kpi = proxy({
            activeMembers: activeEnr,
            totalEnrollments: totalEnr,
            mrr: this._formatCurrency(monthlyRevenue),
            sessionsToday: sessCount,
            attendanceRate: `${attendanceRate}%`,
            expiringSoon: expiringSoonCount,
            activeClasses: activeClasses,
            availableEquipment: availEquip,
            trainerUtilization: `${trainerUtilization}%`,
        });
        this.state.attendanceDashArray = `${(attendanceRate / 100) * 132} 132`;
    }

    /**
     * Returns the ids of employees that act as trainers: assigned on an enrollment,
     * a personal training, a fitness class instructor, or already scheduled today.
     * @param {Array<number>} [extraIds] - Trainer ids already known (e.g. from today's sessions).
     * @returns {Promise<Array<number>>}
     */
    async _getTrainerIds(extraIds = []) {
        const sources = [
            ["x_enrollment", "x_studio_trainer"],
            ["x_personal_training", "x_studio_trainer"],
            ["x_fitness_classes", "x_studio_instructor"],
        ];
        const results = await Promise.all(
            sources.map(([model, field]) =>
                this.orm.searchRead(model, [[field, "!=", false]], [field])
            )
        );
        const ids = new Set(extraIds);
        results.forEach((records, index) => {
            const field = sources[index][1];
            records.forEach((rec) => {
                if (rec[field]) {
                    ids.add(rec[field][0]);
                }
            });
        });
        return [...ids];
    }

    /**
     * Loads the company currency code used to format money values.
     */
    async _loadCurrency() {
        try {
            const companies = await this.orm.searchRead("res.company", [], ["currency_id"], { limit: 1 });
            if (companies.length && companies[0].currency_id) {
                const currencies = await this.orm.read("res.currency", [companies[0].currency_id[0]], ["name"]);
                if (currencies.length && currencies[0].name) {
                    this.currencyCode = currencies[0].name;
                }
            }
        } catch (error) {
            this._reportError("currency", error);
        }
    }

    async _loadEnrollmentByStatus() {
        const STATUS_COLORS = {
            Active: "#00b4d8",
            Draft: "#94a3b8",
            Expired: "#ef4444",
            Renewed: "#10b981",
            Cancelled: "#f97316",
        };

        const enrollments = await this.orm.searchRead(
            "x_enrollment",
            this._getEnrollmentDomain([["x_active", "in", [true, false]]]),
            ["x_studio_status"],
            { context: { active_test: false } }
        );

        const counts = {};
        enrollments.forEach(e => {
            const status = e.x_studio_status || "Unknown";
            counts[status] = (counts[status] || 0) + 1;
        });

        this.state.enrollmentByStatus = Object.keys(counts).map((status) => ({
            status: status,
            count: counts[status],
            color: STATUS_COLORS[status] || "#64748b",
        }));
    }

    async _loadMembershipPlans() {
        const plans = await this.orm.searchRead(
            "x_membership_plans",
            [["x_studio_status", "=", "Active"]],
            ["x_name", "x_studio_value", "x_studio_duration_months"],
            { order: "x_studio_value desc" }
        );
        this.state.membershipPlans = plans;
    }

    // ─────────────────────────────────────────────────────────────
    //  Actionable Operational Panels Data Loaders (Top 5 Records)
    // ─────────────────────────────────────────────────────────────

    /**
     * Queries active enrollments expiring in the next 30 days.
     */
    async _loadUpcomingExpiries() {
        const records = await this.orm.searchRead(
            "x_enrollment",
            this._getEnrollmentDomain([["x_studio_status", "=", "Active"]]),
            [
                "x_name",
                "x_studio_member",
                "x_studio_membership_plan",
                "x_studio_end_date",
            ],
            { order: "x_studio_end_date asc" }
        );

        const today = new Date();
        this.state.upcomingExpiries = records.map((r) => {
            const memberName = r.x_studio_member ? r.x_studio_member[1] : r.x_name || "—";
            let diffDays = 0;
            if (r.x_studio_end_date) {
                const diffTime = new Date(r.x_studio_end_date) - today;
                diffDays = Math.ceil(diffTime / (1000 * 60 * 60 * 24));
            }
            return {
                id: r.id,
                member: memberName,
                memberInitial: memberName.charAt(0).toUpperCase() || "?",
                plan: r.x_studio_membership_plan ? r.x_studio_membership_plan[1] : "—",
                expiryDate: r.x_studio_end_date ? this._formatDate(r.x_studio_end_date) : "—",
                remainingDays: diffDays > 0 ? diffDays : 0,
            };
        });
    }

    /**
     * Loads today's training sessions schedule list.
     */
    async _loadTodaySchedule() {
        const todayStr = this._todayString();
        const records = await this.orm.searchRead(
            "x_training_sessions",
            this._getSessionsDomain([["x_studio_date", "=", todayStr]]),
            [
                "x_name",
                "x_studio_start_time",
                "x_studio_member",
                "x_studio_trainer_1_1",
                "x_studio_fitness_class",
                "x_studio_personal_training",
                "x_studio_status",
            ],
            { order: "x_studio_start_time asc" }
        );

        this.state.todaySchedule = records.map((r) => {
            let sessionTime = "Today";
            if (r.x_studio_start_time) {
                const d = new Date(r.x_studio_start_time);
                sessionTime = d.toLocaleTimeString("en-US", { hour: "2-digit", minute: "2-digit" });
            }
            let type = "Regular";
            if (r.x_studio_fitness_class) type = "Class";
            else if (r.x_studio_personal_training) type = "PT Session";

            const STATUS_LABELS = {
                "Scheduled": "Scheduled",
                "In Progress": "Check In",
                "Completed": "Check Out",
                "Cancelled": "Cancelled"
            };

            return {
                id: r.id,
                time: sessionTime,
                member: r.x_studio_member ? r.x_studio_member[1] : "—",
                trainer: r.x_studio_trainer_1_1 ? r.x_studio_trainer_1_1[1] : "—",
                type: type,
                status: STATUS_LABELS[r.x_studio_status] || r.x_studio_status || "Scheduled",
                statusClass: (r.x_studio_status || "scheduled").toLowerCase().replace(/[^a-z]/g, "_"),
            };
        });
    }

    /**
     * Queries hr.employee and maps active session counts to determine trainer workloads.
     */
    async _loadTrainerAvailability() {
        const todayStr = this._todayString();
        const sessions = await this.orm.searchRead(
            "x_training_sessions",
            this._getSessionsDomain([["x_studio_date", "=", todayStr]]),
            ["x_studio_trainer_1_1"]
        );

        const trainerSessionCounts = {};
        sessions.forEach(s => {
            if (s.x_studio_trainer_1_1 && s.x_studio_trainer_1_1[0]) {
                const tId = s.x_studio_trainer_1_1[0];
                const tName = s.x_studio_trainer_1_1[1];
                if (!trainerSessionCounts[tId]) {
                    trainerSessionCounts[tId] = { name: tName, count: 0 };
                }
                trainerSessionCounts[tId].count++;
            }
        });

        // Only employees assigned as trainer/instructor (or scheduled today)
        const trainerIds = await this._getTrainerIds(
            Object.keys(trainerSessionCounts).map(Number)
        );
        const employees = trainerIds.length
            ? await this.orm.searchRead(
                "hr.employee",
                [["id", "in", trainerIds]],
                ["id", "name", "job_title"]
            )
            : [];

        this.state.trainerAvailability = employees.map(emp => {
            const sessionData = trainerSessionCounts[emp.id] || { count: 0 };
            const sessionsCount = sessionData.count;
            const overloaded = sessionsCount >= TRAINER_OVERLOAD_THRESHOLD;
            return {
                id: emp.id,
                name: emp.name,
                jobTitle: emp.job_title || "Trainer",
                sessionsCount: sessionsCount,
                status: overloaded ? "Overloaded" : "Available",
                statusClass: overloaded ? "overloaded" : "available",
            };
        }).sort((a, b) => b.sessionsCount - a.sessionsCount);
    }

    async _loadClassOpenings() {
        const records = await this.orm.searchRead(
            "x_fitness_classes",
            this._getClassesDomain([["x_studio_selection_1", "=", "Active"]]),
            ["x_name", "x_studio_maximum_capacity", "x_studio_members"]
        );

        this.state.classOpenings = records.map(r => {
            const max = r.x_studio_maximum_capacity || 20;
            const filled = r.x_studio_members ? r.x_studio_members.length : 0;
            const slotsLeft = max - filled;
            const occupancy = Math.round((filled / max) * 100);

            return {
                id: r.id,
                name: r.x_name,
                slotsLeft: slotsLeft > 0 ? slotsLeft : 0,
                occupancy: occupancy,
                max: max,
                filled: filled,
            };
        });
    }

    /**
     * Loads equipment maintenance alerts and status alerts.
     */
    async _loadEquipmentAlerts() {
        const alerts = await this._safeLoad("equipment alerts", async () => {
            const records = await this.orm.searchRead(
                "maintenance.request",
                this._getOpenMaintenanceDomain(),
                ["equipment_id", "name", "priority"]
            );
            return records.map(r => {
                const equip = r.equipment_id;
                let severity = "warning";
                if (r.priority === "3") {
                    severity = "danger";
                }
                return {
                    id: equip[0],
                    name: equip[1],
                    code: r.name || "Under Maintenance",
                    category: "Maintenance",
                    status: "Under Maintenance",
                    severity: severity,
                    message: r.name || "Under Maintenance",
                };
            });
        }, []);

        this.state.equipmentAlerts = alerts;
    }

    /**
     * Prepares aggregated dataset metrics for the 5 dashboard charts.
     */
    async _loadChartsData() {
        const todayStr = this._todayString();

        // 1. Membership Plan Popularity
        const enrollments = await this.orm.searchRead(
            "x_enrollment",
            this._getEnrollmentDomain([["x_studio_status", "=", "Active"]]),
            ["x_studio_membership_plan"]
        );
        const planCounts = {};
        enrollments.forEach(e => {
            if (e.x_studio_membership_plan) {
                const pId = e.x_studio_membership_plan[0];
                const pName = e.x_studio_membership_plan[1];
                if (!planCounts[pId]) {
                    planCounts[pId] = { name: pName, count: 0 };
                }
                planCounts[pId].count++;
            }
        });
        const planPopularity = Object.keys(planCounts).map(id => ({
            id: parseInt(id),
            name: planCounts[id].name,
            count: planCounts[id].count
        }));

        // 2. Class Capacity Utilization
        const classes = await this.orm.searchRead(
            "x_fitness_classes",
            this._getClassesDomain([["x_studio_selection_1", "=", "Active"]]),
            ["x_name", "x_studio_maximum_capacity", "x_studio_members"]
        );
        const classUtilization = classes.map(c => {
            const count = c.x_studio_members ? c.x_studio_members.length : 0;
            const max = c.x_studio_maximum_capacity || 20;
            return {
                id: c.id,
                name: c.x_name,
                utilization: Math.round((count / max) * 100),
            };
        });

        // 3. Equipment Status
        const equipmentStatus = await this._safeLoad("equipment status", async () => {
            const allEquipCount = await this.orm.searchCount("maintenance.equipment", []);
            const busyEquipIds = await this.orm.searchRead(
                "maintenance.request",
                this._getOpenMaintenanceDomain(),
                ["equipment_id"]
            );
            const busyIds = new Set(busyEquipIds.map(r => r.equipment_id[0]));
            const busyCount = busyIds.size;
            const availCount = Math.max(0, allEquipCount - busyCount);

            return [
                { status: "Available", count: availCount, type: "available" },
                { status: "Under Maintenance", count: busyCount, type: "maintenance" }
            ];
        }, []);

        // 4. Trainer Workload Today (for Radar calculations/workload calculations)
        const sessionsToday = await this.orm.searchRead(
            "x_training_sessions",
            this._getSessionsDomain([["x_studio_date", "=", todayStr]]),
            ["x_studio_status", "x_studio_trainer_1_1"]
        );
        const trainerSessions = {};
        sessionsToday.forEach(s => {
            const tName = s.x_studio_trainer_1_1 ? s.x_studio_trainer_1_1[1] : "Unassigned";
            const tId = s.x_studio_trainer_1_1 ? s.x_studio_trainer_1_1[0] : false;
            const status = s.x_studio_status || "Scheduled";

            if (!trainerSessions[tName]) {
                trainerSessions[tName] = { id: tId, Scheduled: 0, "In Progress": 0, Completed: 0, Cancelled: 0 };
            }
            if (status in trainerSessions[tName]) {
                trainerSessions[tName][status]++;
            } else {
                trainerSessions[tName].Scheduled++;
            }
        });

        const trainerWorkload = Object.keys(trainerSessions).map(name => ({
            name,
            id: trainerSessions[name].id,
            scheduled: trainerSessions[name].Scheduled,
            inProgress: trainerSessions[name]["In Progress"],
            completed: trainerSessions[name].Completed,
            cancelled: trainerSessions[name].Cancelled,
        }));

        // 5. Monthly Revenue Trend — directly from posted customer invoices
        //    move_type = 'out_invoice', state = 'posted', grouped by invoice_date
        const monthNames = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
        const todayDate = new Date();

        // Build the 6-month window (current month included)
        const monthlyRevenueMap = {};
        for (let i = 5; i >= 0; i--) {
            const d = new Date(todayDate.getFullYear(), todayDate.getMonth() - i, 1);
            const key = `${monthNames[d.getMonth()]} ${d.getFullYear()}`;
            monthlyRevenueMap[key] = { label: monthNames[d.getMonth()], revenue: 0, sortKey: d.getTime() };
        }

        // Determine date range for the query (oldest month start → today)
        const windowStart = new Date(todayDate.getFullYear(), todayDate.getMonth() - 5, 1);
        const windowStartStr = `${windowStart.getFullYear()}-${String(windowStart.getMonth() + 1).padStart(2, "0")}-01`;
        const windowEndStr = this._todayString();

        // Base domain: paid posted outgoing invoices within the 6-month window
        const invoiceDomain = [
            ["move_type", "=", "out_invoice"],
            ["state", "=", "posted"],
            ["payment_state", "=", "paid"],
            ["invoice_date", "!=", false],
            ["invoice_date", ">=", windowStartStr],
            ["invoice_date", "<=", windowEndStr],
        ];

        // Apply dashboard date filters to invoice_date when set
        if (this.state.filters.dateStart) {
            invoiceDomain.push(["invoice_date", ">=", this.state.filters.dateStart]);
        }
        if (this.state.filters.dateEnd) {
            invoiceDomain.push(["invoice_date", "<=", this.state.filters.dateEnd]);
        }

        const invoices = await this.orm.searchRead(
            "account.move",
            invoiceDomain,
            ["invoice_date", "amount_total"]
        );

        invoices.forEach(inv => {
            if (!inv.invoice_date) return;
            const invDate = new Date(inv.invoice_date);
            const key = `${monthNames[invDate.getMonth()]} ${invDate.getFullYear()}`;
            if (key in monthlyRevenueMap) {
                monthlyRevenueMap[key].revenue += inv.amount_total;
            }
        });

        const revenueTrend = Object.keys(monthlyRevenueMap)
            .map(k => monthlyRevenueMap[k])
            .sort((a, b) => a.sortKey - b.sortKey)
            .map(r => ({ month: r.label, revenue: Math.round(r.revenue) }));

        this.state.chartsData = proxy({
            planPopularity,
            classUtilization,
            equipmentStatus,
            trainerWorkload,
            revenueTrend,
        });
    }

    // ─────────────────────────────────────────────────────────────
    //  Advanced Insights Loader (4 Compact Metrics)
    // ─────────────────────────────────────────────────────────────

    async _loadAdvancedInsights() {
        let topTrainer = "—";
        let topTrainerId = false;
        const data = this.state.chartsData.trainerWorkload;
        if (data && data.length > 0) {
            const sorted = [...data].sort((a, b) => b.completed - a.completed);
            if (sorted[0] && sorted[0].completed > 0) {
                topTrainer = sorted[0].name;
                topTrainerId = sorted[0].id;
            }
        }

        let highestPlanName = "—";
        let highestPlanId = false;
        const popularity = this.state.chartsData.planPopularity;
        if (popularity && popularity.length > 0) {
            const sorted = [...popularity].sort((a, b) => b.count - a.count);
            if (sorted[0]) {
                highestPlanName = sorted[0].name;
                highestPlanId = sorted[0].id;
            }
        }

        let renewalRate = 0;
        const statusData = this.state.enrollmentByStatus || [];
        const renewed = (statusData.find(s => s.status === "Renewed") || { count: 0 }).count;
        const expired = (statusData.find(s => s.status === "Expired") || { count: 0 }).count;
        const cancelled = (statusData.find(s => s.status === "Cancelled") || { count: 0 }).count;
        const totalConcluded = renewed + expired + cancelled;
        if (totalConcluded > 0) {
            renewalRate = Math.round((renewed / totalConcluded) * 100);
        }

        const equipUtil = await this._safeLoad("equipment utilization", async () => {
            const allEquip = await this.orm.searchRead("maintenance.equipment", [], ["id"]);
            const totalEquip = allEquip.length;
            const busyEquipIds = await this.orm.searchRead(
                "maintenance.request",
                this._getOpenMaintenanceDomain(),
                ["equipment_id"]
            );
            const busyIds = new Set(busyEquipIds.map(r => r.equipment_id[0]));
            const availEquip = Math.max(0, totalEquip - busyIds.size);
            return totalEquip > 0 ? Math.round((availEquip / totalEquip) * 100) : 0;
        }, 0);

        this.state.insights = proxy({
            topTrainer: topTrainer,
            topTrainerId: topTrainerId,
            highestPlan: highestPlanName,
            highestPlanId: highestPlanId,
            renewalRate: `${renewalRate}%`,
            equipUtilization: `${equipUtil}%`,
        });
    }

    // ─────────────────────────────────────────────────────────────
    //  Dynamic Filter Domain Getters (Opening Odoo views)
    // ─────────────────────────────────────────────────────────────

    get activeMembersDomain() {
        return JSON.stringify(this._getEnrollmentDomain([["x_studio_status", "=", "Active"]]));
    }
    get mrrDomain() {
        return JSON.stringify(this._getEnrollmentDomain([["x_studio_status", "=", "Active"]]));
    }
    get sessionsTodayDomain() {
        return JSON.stringify(this._getSessionsDomain([["x_studio_date", "=", this._todayString()]]));
    }
    get attendanceDomain() {
        return JSON.stringify(this._getSessionsDomain([["x_studio_date", "=", this._todayString()]]));
    }
    get expiringSoonDomain() {
        const todayStr = this._todayString();
        const today = new Date();
        const sevenDaysLater = new Date();
        sevenDaysLater.setDate(today.getDate() + 7);
        const sevenDaysLaterStr = `${sevenDaysLater.getFullYear()}-${String(sevenDaysLater.getMonth() + 1).padStart(2, "0")}-${String(sevenDaysLater.getDate()).padStart(2, "0")}`;
        return JSON.stringify(this._getEnrollmentDomain([
            ["x_studio_status", "=", "Active"],
            ["x_studio_end_date", ">=", todayStr],
            ["x_studio_end_date", "<=", sevenDaysLaterStr]
        ]));
    }
    get activeClassesDomain() {
        return JSON.stringify(this._getClassesDomain([["x_studio_selection_1", "=", "Active"]]));
    }
    get availableEquipmentDomain() {
        return JSON.stringify(this._getEquipmentDomain([["id", "in", this.state.availableEquipmentIds || []]]));
    }
    get trainerUtilizationDomain() {
        return JSON.stringify(this._getSessionsDomain([["x_studio_date", "=", this._todayString()]]));
    }

    // ─────────────────────────────────────────────────────────────
    //  Interactive Click & Export Helpers
    // ─────────────────────────────────────────────────────────────

    /**
     * Triggers Odoo action client to open standard list/form views for clicked KPI cards.
     * @param {string} model - The database model to view.
     * @param {Array} domain - The filter domain array.
     * @param {string} title - The header title of the target list view.
     */
    onTileClick(model, domain, title) {
        // domain may be an array or a JSON string (backward-compat)
        const resolvedDomain = Array.isArray(domain) ? domain : JSON.parse(domain);
        this.actionService.doAction({
            type: "ir.actions.act_window",
            name: title,
            res_model: model,
            views: [[false, "list"], [false, "form"]],
            domain: resolvedDomain,
            target: "current",
        });
    }

    onClickSession(sess) {
        this.onTileClick("x_training_sessions",
            [["id", "=", sess.id]], "Session - " + sess.member);
    }

    onClickTrainerSessions(trainer) {
        this.onTileClick("x_training_sessions",
            [["x_studio_trainer_1_1", "=", trainer.id],
            ["x_studio_date", "=", this._todayString()]],
            "Today's Sessions - " + trainer.name);
    }

    onClickEquipment(equip) {
        this.onTileClick("maintenance.equipment", [["id", "=", equip.id]], equip.name);
    }

    exportTableCSV(type) {
        let data = [];
        let headers = [];
        let filename = "";

        if (type === 'expiries') {
            data = this.state.upcomingExpiries;
            headers = ["Member", "Plan", "Expiry Date", "Remaining Days"];
            filename = "Upcoming_Expiries.csv";
        } else if (type === 'schedule') {
            data = this.state.todaySchedule;
            headers = ["Time", "Member", "Trainer", "Type", "Status"];
            filename = "Today_Schedule.csv";
        } else if (type === 'openings') {
            data = this.state.classOpenings;
            headers = ["Class", "Slots Left", "Occupancy %", "Capacity"];
            filename = "Class_Openings.csv";
        } else if (type === 'trainers') {
            data = this.state.trainerAvailability;
            headers = ["Trainer", "Job Title", "Sessions Today", "Status"];
            filename = "Trainer_Availability.csv";
        } else if (type === 'alerts') {
            data = this.state.equipmentAlerts;
            headers = ["Equipment", "Code", "Category", "Status", "Maintenance Info"];
            filename = "Equipment_Alerts.csv";
        }

        if (data.length === 0) return;

        let csvContent = "data:text/csv;charset=utf-8," + headers.join(",") + "\n";
        data.forEach(item => {
            let row = [];
            if (type === 'expiries') {
                row = [item.member, item.plan, item.expiryDate, item.remainingDays];
            } else if (type === 'schedule') {
                row = [item.time, item.member, item.trainer, item.type, item.status];
            } else if (type === 'openings') {
                row = [item.name, item.slotsLeft, item.occupancy, item.max];
            } else if (type === 'trainers') {
                row = [item.name, item.jobTitle, item.sessionsCount, item.status];
            } else if (type === 'alerts') {
                row = [item.name, item.code, item.category, item.status, item.message];
            }
            csvContent += row.map(v => `"${String(v).replace(/"/g, '""')}"`).join(",") + "\n";
        });

        const encodedUri = encodeURI(csvContent);
        const link = document.createElement("a");
        link.setAttribute("href", encodedUri);
        link.setAttribute("download", filename);
        document.body.appendChild(link);
        link.click();
        document.body.removeChild(link);
    }

    // ─────────────────────────────────────────────────────────────
    //  Chart.js Render Actions (5 Management Charts Rendered Inline)
    // ─────────────────────────────────────────────────────────────

    /**
     * Instantiates the 5 Chart.js objects (Radar, Line, Bar, Polar, Pie) on the template canvases.
     */
    _initCharts() {
        this._destroyCharts();

        if (typeof Chart === "undefined") return;

        // Helper to safely destroy any chart on a canvas
        const safeDestroy = (canvas) => {
            if (!canvas || !canvas.isConnected) return;
            try {
                const existing = Chart.getChart(canvas);
                if (existing) {
                    existing.destroy();
                }
            } catch (error) {
                this._reportError("chart cleanup", error);
            }
        };

        const textColor = "#94a3b8";
        const gridColor = "rgba(255, 255, 255, 0.05)";

        const self = this;

        // 1. Radar Chart - Membership Plan Popularity
        const canvas1 = document.getElementById("planPopularityChart");
        if (canvas1) {
            safeDestroy(canvas1);
            const data = this.state.chartsData.planPopularity;
            this.charts.planPopularity = new Chart(canvas1, {
                type: "radar",
                data: {
                    labels: data.map(d => d.name),
                    datasets: [{
                        label: "Plan Popularity",
                        data: data.map(d => d.count),
                        borderColor: "#818cf8",
                        backgroundColor: "rgba(99, 102, 241, 0.2)",
                        pointBackgroundColor: "#818cf8",
                        pointBorderColor: "#ffffff",
                        pointRadius: 3
                    }]
                },
                options: {
                    responsive: true,
                    maintainAspectRatio: false,
                    plugins: {
                        legend: {
                            display: false
                        }
                    },
                    scales: {
                        r: {
                            grid: { color: gridColor },
                            angleLines: { color: gridColor },
                            ticks: { backdropColor: "transparent", color: textColor }
                        }
                    },
                    onClick: (ev, elements) => {
                        if (elements.length > 0) {
                            const index = elements[0].index;
                            const plan = data[index];
                            self.onTileClick("x_enrollment", self._getEnrollmentDomain([["x_studio_membership_plan", "=", plan.id], ["x_studio_status", "=", "Active"]]), `Active Members - ${plan.name}`);
                        }
                    }
                }
            });
        }

        // 2. Line Chart - Monthly Revenue Trend
        const canvas2 = document.getElementById("monthlyRevenueTrendChart");
        if (canvas2) {
            safeDestroy(canvas2);
            const data = this.state.chartsData.revenueTrend;
            this.charts.revenueTrend = new Chart(canvas2, {
                type: "line",
                data: {
                    labels: data.map(d => d.month),
                    datasets: [{
                        label: "Revenue Trend",
                        data: data.map(d => d.revenue),
                        borderColor: "#38bdf8",
                        backgroundColor: "rgba(14, 165, 233, 0.16)",
                        fill: true,
                        tension: 0.4,
                        pointBackgroundColor: "#38bdf8",
                        pointBorderColor: "#ffffff",
                        pointRadius: 4,
                        pointHoverRadius: 6
                    }]
                },
                options: {
                    responsive: true,
                    maintainAspectRatio: false,
                    scales: {
                        x: { grid: { color: gridColor }, ticks: { color: textColor } },
                        y: { grid: { color: gridColor }, ticks: { color: textColor } }
                    }
                }
            });
        }

        // 3. Horizontal Bar Chart - Class Capacity Utilization
        const canvas3 = document.getElementById("classCapacityUtilizationChart");
        if (canvas3) {
            safeDestroy(canvas3);
            const data = this.state.chartsData.classUtilization;
            this.charts.classUtilization = new Chart(canvas3, {
                type: "bar",
                data: {
                    labels: data.map(d => d.name),
                    datasets: [{
                        label: "Utilization %",
                        data: data.map(d => d.utilization),
                        backgroundColor: "#6366f1",
                        borderRadius: 8
                    }]
                },
                options: {
                    indexAxis: "y",
                    responsive: true,
                    maintainAspectRatio: false,
                    plugins: {
                        legend: {
                            display: false
                        }
                    },
                    scales: {
                        x: { grid: { color: gridColor }, ticks: { color: textColor } },
                        y: { grid: { color: gridColor }, ticks: { color: textColor } }
                    },
                    onClick: (ev, elements) => {
                        if (elements.length > 0) {
                            const index = elements[0].index;
                            const cls = data[index];
                            self.onTileClick("x_fitness_classes", [["id", "=", cls.id]], cls.name);
                        }
                    }
                }
            });
        }

        // 4. Polar Area Chart - Trainer Performance Metrics (Completed Sessions)
        const canvas4 = document.getElementById("trainerPerformanceRadarChart");
        if (canvas4) {
            safeDestroy(canvas4);
            const workload = this.state.chartsData.trainerWorkload || [];
            // Sort to find the top active trainers by completed sessions
            const topTrainers = [...workload]
                .filter(t => t.id && t.name !== "Unassigned")
                .sort((a, b) => b.completed - a.completed)
                .slice(0, 5);

            const datasets = [{
                data: topTrainers.map(t => t.completed),
                backgroundColor: ["#6366f1", "#06b6d4", "#10b981", "#f97316", "#ec4899"]
            }];

            // Fallback if no trainers exist
            const hasCompleted = topTrainers.length > 0 && datasets[0].data.some(val => val > 0);
            if (!hasCompleted) {
                datasets[0].data = [0];
                datasets[0].backgroundColor = ["rgba(255, 255, 255, 0.1)"];
            }

            this.charts.radar = new Chart(canvas4, {
                type: "polarArea",
                data: {
                    labels: hasCompleted ? topTrainers.map(t => t.name) : ["No Completed Sessions"],
                    datasets: datasets
                },
                options: {
                    responsive: true,
                    maintainAspectRatio: false,
                    plugins: {
                        legend: {
                            position: "bottom",
                            labels: {
                                boxWidth: 10,
                                font: { size: 10 },
                                color: textColor
                            }
                        }
                    },
                    scales: {
                        r: {
                            grid: { color: gridColor },
                            ticks: { backdropColor: "transparent", color: textColor, showLabelBackdrop: false }
                        }
                    },
                    onClick: (ev, elements) => {
                        if (elements.length > 0 && topTrainers.length > 0) {
                            const index = elements[0].index;
                            const trainer = topTrainers[index];
                            self.onTileClick("x_training_sessions", self._getSessionsDomain([["x_studio_trainer_1_1", "=", trainer.id]]), `Sessions - ${trainer.name}`);
                        }
                    }
                }
            });
        }

        // 5. Pie Chart - Equipment Status
        const canvas5 = document.getElementById("equipmentStatusPolarChart");
        if (canvas5) {
            safeDestroy(canvas5);
            const data = this.state.chartsData.equipmentStatus;
            this.charts.equipmentStatus = new Chart(canvas5, {
                type: "pie",
                data: {
                    labels: data.map(d => d.status),
                    datasets: [{
                        data: data.map(d => d.count),
                        backgroundColor: ["#10b981", "#ef4444", "#f59e0b", "#64748b"]
                    }]
                },
                options: {
                    responsive: true,
                    maintainAspectRatio: false,
                    plugins: {
                        legend: {
                            position: "bottom",
                            labels: {
                                boxWidth: 10,
                                font: { size: 10 },
                                color: textColor
                            }
                        }
                    },
                    onClick: (ev, elements) => {
                        if (elements.length > 0) {
                            const index = elements[0].index;
                            const item = data[index];
                            if (item.type === "available") {
                                self.onTileClick("maintenance.equipment", [["id", "in", self.state.availableEquipmentIds || []]], `Available Equipment`);
                            } else {
                                self.onTileClick("maintenance.equipment", [["id", "in", self.state.underMaintenanceIds || []]], `Equipment Under Maintenance`);
                            }
                        }
                    }
                }
            });
        }
    }

    // ─────────────────────────────────────────────────────────────
    //  Utility Helpers
    // ─────────────────────────────────────────────────────────────

    _todayString() {
        const d = new Date();
        const year = d.getFullYear();
        const month = String(d.getMonth() + 1).padStart(2, "0");
        const day = String(d.getDate()).padStart(2, "0");
        return `${year}-${month}-${day}`;
    }

    _formatDate(dateStr) {
        if (!dateStr) return "—";
        const d = new Date(dateStr);
        if (Number.isNaN(d.getTime())) {
            return dateStr;
        }
        return d.toLocaleDateString("en-US", {
            year: "numeric",
            month: "short",
            day: "numeric",
        });
    }

    _formatDateDisplay(d) {
        return d.toLocaleDateString("en-US", {
            weekday: "long",
            year: "numeric",
            month: "long",
            day: "numeric",
        });
    }

    _formatTimeDisplay(d) {
        return d.toLocaleTimeString("en-US", {
            hour: "2-digit",
            minute: "2-digit",
        });
    }

    _formatCurrency(value) {
        const currency = this.currencyCode || "USD";
        const amount = value || 0;
        try {
            return new Intl.NumberFormat("en-US", {
                style: "currency",
                currency: currency,
                minimumFractionDigits: 0,
                maximumFractionDigits: 0,
            }).format(amount);
        } catch (error) {
            return `${currency} ${Math.round(amount)}`;
        }
    }
}

// Register the client action
registry.category("actions").add("fitness_center_saas.fitness_dashboard", FitnessDashboard);