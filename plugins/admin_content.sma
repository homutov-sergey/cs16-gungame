// Скины оружия, модели игроков и музыка, выбранные в веб-админке.
// configs/admin-content.ini пишет admin/content.py, строки: <тип> <ключ> <путь>
#include <amxmodx>
#include <reapi>

#pragma semicolon 1

const WEAPON_SLOTS = 32;
const PATH_LEN = 96;

enum { SOUND_JOIN, SOUND_END, SOUND_LISTS };

new ViewModel[WEAPON_SLOTS][PATH_LEN], WeaponModel[WEAPON_SLOTS][PATH_LEN];
new Array:Models[2], Array:Sounds[SOUND_LISTS];

public plugin_precache() {
	for (new i = 0; i < 2; i++) Models[i] = ArrayCreate(32);
	for (new i = 0; i < SOUND_LISTS; i++) Sounds[i] = ArrayCreate(PATH_LEN);

	new file[PATH_LEN];
	get_localinfo("amxx_configsdir", file, charsmax(file));
	add(file, charsmax(file), "/admin-content.ini");
	new handle = fopen(file, "rt");
	if (!handle) return;

	new line[192], type[16], key[24], path[PATH_LEN];
	while (fgets(handle, line, charsmax(line))) {
		trim(line);
		if (!line[0] || line[0] == ';' || parse(line, type, charsmax(type), key, charsmax(key), path, charsmax(path)) != 3) continue;
		loadLine(type, key, path);
	}
	fclose(handle);
}

loadLine(const type[], const key[], const path[]) {
	if (equal(type, "model")) {
		new file[PATH_LEN];
		formatex(file, charsmax(file), "models/player/%s/%s.mdl", path, path);
		if (!file_exists(file)) return;
		precache_model(file);
		formatex(file, charsmax(file), "models/player/%s/%sT.mdl", path, path);
		if (file_exists(file)) precache_model(file);
		ArrayPushString(Models[equal(key, "ct") ? 1 : 0], path);
		return;
	}

	// Несуществующий файл в precache роняет сервер, поэтому проверяем заранее
	if (!file_exists(path)) return;

	if (equal(type, "music")) {
		if (equal(path[strlen(path) - 4], ".wav")) precache_sound(path[6]); // без "sound/"
		else precache_generic(path);
		ArrayPushString(Sounds[equal(key, "end") ? SOUND_END : SOUND_JOIN], path);
		return;
	}

	new weapon[32];
	formatex(weapon, charsmax(weapon), "weapon_%s", key);
	new id = get_weaponid(weapon);
	if (!(0 < id < WEAPON_SLOTS)) return;
	precache_model(path);
	if (equal(type, "view")) copy(ViewModel[id], charsmax(ViewModel[]), path);
	else if (equal(type, "hand")) copy(WeaponModel[id], charsmax(WeaponModel[]), path);
}

public plugin_init() {
	register_plugin("Admin Content", "1.0", "cs16-gungame");
	RegisterHookChain(RG_CBasePlayerWeapon_DefaultDeploy, "OnDeploy", false);
	RegisterHookChain(RG_CBasePlayer_Spawn, "OnSpawn", true);
	RegisterHookChain(RG_RoundEnd, "OnRoundEnd", true);
}

public OnDeploy(const item, const view[], const hand[]) {
	new id = get_member(item, m_iId);
	if (!(0 < id < WEAPON_SLOTS) || containi(view, "shield") != -1) return HC_CONTINUE;
	if (ViewModel[id][0]) SetHookChainArg(2, ATYPE_STRING, ViewModel[id]);
	if (WeaponModel[id][0]) SetHookChainArg(3, ATYPE_STRING, WeaponModel[id]);
	return HC_CONTINUE;
}

public OnSpawn(const id) {
	if (!is_user_alive(id)) return;
	new list;
	switch (get_member(id, m_iTeam)) {
		case TEAM_TERRORIST: list = 0;
		case TEAM_CT: list = 1;
		default: return;
	}
	new count = ArraySize(Models[list]);
	if (!count) return;
	new model[32];
	ArrayGetString(Models[list], id % count, model, charsmax(model));
	rg_set_user_model(id, model);
}

public client_putinserver(id) {
	if (!is_user_bot(id) && !is_user_hltv(id)) set_task(3.0, "PlayJoin", id);
}

public client_disconnected(id) {
	remove_task(id);
}

public PlayJoin(id) {
	if (is_user_connected(id)) play(id, SOUND_JOIN);
}

public OnRoundEnd(const WinStatus:status, const ScenarioEventEndRound:event) {
	if (event != ROUND_GAME_COMMENCE) play(0, SOUND_END);
}

play(const id, const list) {
	new count = ArraySize(Sounds[list]);
	if (!count) return;
	new path[PATH_LEN];
	ArrayGetString(Sounds[list], random(count), path, charsmax(path));
	if (equal(path[strlen(path) - 4], ".wav")) client_cmd(id, "spk ^"%s^"", path[6]);
	else client_cmd(id, "mp3 play ^"%s^"", path);
}
